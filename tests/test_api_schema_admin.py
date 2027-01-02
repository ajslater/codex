"""
What the admin area sends, in the shapes no other test gets.

:mod:`tests.api_schema_check` holds every response here against the API schema,
so these tests only have to ask, and to show that the answer was the one meant.
Nothing here leaves the test: the librarian's queue, the mail server and the
online sources are fakes, and user data is dumped to a temporary folder.
"""

import json
import re
import shutil
from datetime import UTC, datetime
from typing import Any, Final, override
from unittest.mock import patch

from comicbox.exceptions import ReadingListFetchError
from comicbox.readinglists.formats.metron_api import MetronListSummary
from comicbox.readinglists.sources.catalog import CatalogEntry
from django.contrib.auth.models import Group, User
from django.core.cache import caches
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from codex.choices.admin import AdminFlagChoices
from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.scribe.readinglists.errors import add_reading_list_error
from codex.librarian.scribe.readinglists.service import SourceSpec, import_document
from codex.librarian.scribe.readinglists.sync import sync_tag_lists
from codex.models import (
    AdminFlag,
    AgeRatingMetron,
    CustomCover,
    FailedImport,
    LibrarianStatus,
    Library,
    ReadingList,
    ReadingListSeriesMapping,
    ReadingListSource,
    Series,
    StoryArc,
)
from codex.models.auth import GroupAuth, UserAuth
from codex.models.identifier import Identifier, IdentifierSource, IdentifierType
from codex.models.readinglist import ReadingListSourceKind
from codex.startup import init_admin_flags, init_settings_defaults, init_timestamps
from tests.api_schema import api_schema, area_of
from tests.test_reading_list_combine import _CBL, _document
from tests.test_reading_list_fetch import _FakeSession
from tests.test_reading_lists import ReadingListFixture
from tests.tmp_dirs import tmp_dir

_ADMIN: Final = "/api/v4/admin"
_JSON: Final = "application/json"
_PW: Final = "test-pw-hush-S106"
_OK: Final = 200
_CREATED: Final = 201
_ACCEPTED: Final = 202
_NO_CONTENT: Final = 204
_BAD_REQUEST: Final = 400
_FORBIDDEN: Final = 403
_NOT_FOUND: Final = 404
_CONFLICT: Final = 409
_NO_PK: Final = 999_999
_TMP_DIR: Final = tmp_dir("codex.tests.api_schema_admin")
_LISTS: Final = "/reading-lists"
_SESSION: Final = "codex.views.admin.reading_lists.imports.reading_list_session"
_USER_VIEW: Final = "codex.views.admin.user"
_EMAIL_VIEW: Final = "codex.views.admin.email"
# A date with a time zone and one without microseconds look different.
_WHEN: Final = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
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
    ("DELETE", f"/custom-covers/{_NO_PK}", {}),
    ("POST", "/reading-lists/bulk", {"action": "delete", "pks": "x"}),
    ("POST", "/reading-lists/bulk", {"action": "x", "pks": [_NO_PK]}),
    ("POST", "/reading-lists/combine", {}),
    ("POST", "/reading-lists/import", {}),
    ("POST", "/reading-lists/preview", {"sources": "{"}),
    ("POST", "/reading-lists/series-mappings", {}),
    ("DELETE", "/reading-lists/series-mappings", {}),
    ("GET", "/reading-lists/search?source=x", {}),
)
_UNKNOWN: Final = (
    ("GET", f"/users/{_NO_PK}"),
    ("PATCH", f"/users/{_NO_PK}"),
    ("DELETE", f"/users/{_NO_PK}"),
    ("POST", f"/users/{_NO_PK}/revoke-keys"),
    ("GET", f"/groups/{_NO_PK}"),
    ("PATCH", f"/groups/{_NO_PK}"),
    ("DELETE", f"/groups/{_NO_PK}"),
    ("GET", f"/libraries/{_NO_PK}"),
    ("PATCH", f"/libraries/{_NO_PK}"),
    ("DELETE", f"/libraries/{_NO_PK}"),
    ("GET", "/flags/x"),
    ("PATCH", "/flags/x"),
    ("GET", f"/reading-lists/{_NO_PK}"),
    ("PATCH", f"/reading-lists/{_NO_PK}"),
    ("DELETE", f"/reading-lists/{_NO_PK}"),
    ("POST", f"/reading-lists/{_NO_PK}/refresh"),
    ("PUT", f"/reading-lists/{_NO_PK}/sources"),
    ("POST", f"/reading-lists/{_NO_PK}/sources/1"),
    ("DELETE", f"/reading-lists/{_NO_PK}/sources/1"),
)


class _AskMixin(TestCase):
    """Ask as an admin, with nothing listening to the librarian's queue."""

    def log_in(self) -> None:
        """Log in an admin."""
        for name in ("default", "tagging"):
            caches[name].clear()
        init_admin_flags()
        init_timestamps()
        init_settings_defaults()
        self.admin = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="admin", password=_PW, is_staff=True
        )
        self.client.force_login(self.admin)
        patcher = patch.object(LIBRARIAN_QUEUE, "put")
        self.put = patcher.start()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.addCleanup(patcher.stop)

    def ask(
        self, method: str, suffix: str, status_code: int = _OK, data: Any = None
    ) -> Any:
        """Request something of the admin area."""
        response = self.client.generic(
            method,
            f"{_ADMIN}{suffix}",
            data="" if data is None else json.dumps(data),
            content_type=_JSON,
        )
        assert response.status_code == status_code, response.status_code
        return response.json() if response.content else None

    def data(self, method: str, suffix: str, status_code: int = _OK, **data) -> Any:
        """Return the data of an enveloped answer."""
        return self.ask(method, suffix, status_code, data or None)["data"]

    def save(
        self, suffix: str, resource: str, status_code: int = _OK, **attributes
    ) -> Any:
        """Create a JSON:API resource, or change the one that the URL names."""
        name, _, pk = suffix.strip("/").partition("/")
        assert name == resource
        data = {"type": resource, "attributes": attributes}
        if pk:
            data["id"] = pk
        method = "PATCH" if pk else "POST"
        return self.ask(method, suffix, status_code, {"data": data})


class AdminAreaTests(_AskMixin):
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
                suffix = re.sub(r"\{\w+\}", "1", path).removeprefix(_ADMIN)
                body = self.ask(method.upper(), suffix, _FORBIDDEN)
                # JSON:API has its errors by field; the envelope lists them.
                assert body["errors"]

    def test_bad_input(self) -> None:
        for method, suffix, data in _BAD_INPUT:
            with self.subTest(method=method, suffix=suffix, keys=list(data)):
                body = self.ask(method, suffix, _BAD_REQUEST, data)
                assert body["errors"] or body["data"]

    def test_unknown(self) -> None:
        for method, suffix in _UNKNOWN:
            with self.subTest(method=method, suffix=suffix):
                assert self.ask(method, suffix, _NOT_FOUND, {})["errors"]

    # Resources

    def _rating(self) -> AgeRatingMetron:
        rating = AgeRatingMetron.objects.filter(index__gte=0).first()
        assert rating
        return rating

    def _user(self, **fields) -> User:
        return User.objects.create_user(username="reader", password=_PW, **fields)

    def test_users(self) -> None:
        user = self._user(last_login=_WHEN)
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
        body = self.save(f"/users/{user.pk}", "users", _BAD_REQUEST, username="")
        assert body["errors"].keys() == {"username"}
        # An id that is not the URL's is a conflict.
        data = {"type": "users", "id": "0", "attributes": {}}
        self.ask("PATCH", f"/users/{user.pk}", _CONFLICT, {"data": data})

    def test_delete_a_user(self) -> None:
        user = self._user()
        assert self.ask("DELETE", f"/users/{user.pk}", _NO_CONTENT) is None
        assert not User.objects.filter(pk=user.pk).exists()

    def test_delete_users(self) -> None:
        pk = self._user().pk
        body = self.data(
            "POST", "/users/bulk", action="delete", ids=[pk, self.admin.pk, _NO_PK]
        )
        assert body["deleted"] == [pk]
        assert [skip["reason"] for skip in body["skipped"]] == ["self", "not_found"]

    def test_a_weak_password(self) -> None:
        suffix = f"/users/{self._user().pk}/password"
        self.ask("POST", suffix, _BAD_REQUEST, {})
        self.ask("POST", suffix, _BAD_REQUEST, {"password": "1"})

    def _verify(self, pk: int, status_code: int = _OK) -> Any:
        return self.ask("POST", f"/users/{pk}/send-verification", status_code)

    def test_send_a_verification(self) -> None:
        user = self._user(is_active=False)
        self._verify(user.pk, _BAD_REQUEST)
        with (
            patch(f"{_USER_VIEW}.email_enabled", return_value=True),
            patch(f"{_USER_VIEW}.registration_settings") as settings,
        ):
            flag = AdminFlag.objects.filter(
                key=AdminFlagChoices.REGISTER_VERIFICATION.value
            )
            flag.update(on=False)
            self._verify(user.pk, _BAD_REQUEST)
            flag.update(on=True)
            self._verify(_NO_PK, _NOT_FOUND)
            self._verify(self.admin.pk, _CONFLICT)
            self._verify(user.pk, _BAD_REQUEST)
            settings.REGISTER_VERIFICATION_EMAIL_SENDER.assert_not_called()
            User.objects.filter(pk=user.pk).update(email="reader@example.invalid")
            assert self._verify(user.pk)["data"].keys() == {"detail"}
            settings.REGISTER_VERIFICATION_EMAIL_SENDER.assert_called_once()

    def test_groups(self) -> None:
        group = Group.objects.create(name="G")
        GroupAuth.objects.create(group=group, exclude=True)
        group.user_set.add(self.admin)  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[unresolved-attribute]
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
        self.ask("DELETE", f"/groups/{bare.pk}", _NO_CONTENT)

    def test_a_library(self) -> None:
        library = Library.objects.create(path=str(_TMP_DIR), last_poll=_WHEN)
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
        folders = {"BACKUP_DB_DIR": _TMP_DIR / "backups", "CONFIG_PATH": _TMP_DIR}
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
            preactive=_WHEN,
            active=_WHEN,
            eta=_WHEN,
            retry_at=_WHEN,
        )
        (status,) = self.data("GET", "/tasks")["results"]
        assert status["total"]
        page = self.data("GET", "/tasks/all?limit=1")
        assert len(page["results"]) == 1
        assert page["next"]
        assert page["previous"] is None


class _SearchableSession(_FakeSession):
    """The fake session, with something to search for."""

    entries = (
        CatalogEntry("a/b/c.cbl", "1", 1, "A", "B", "cbro"),
        CatalogEntry("c.cbl", "2", 1),
    )

    def search_catalog(self, _query: str) -> tuple[CatalogEntry, ...]:
        return self.entries

    def search_metron(self, *, name: str | None, curator: str | None):
        if curator:
            reason = "No token."
            raise ReadingListFetchError(reason)
        private = bool(name)
        return [
            MetronListSummary(1, "A", "Event", private, "cbro", "a", 4.5, 2, _WHEN),
            MetronListSummary(2, "B", "Event", private, None, "a", None, 0, _WHEN),
        ]


class AdminReadingListAreaTests(_AskMixin, ReadingListFixture):
    """What an admin is told of reading lists."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.log_in()
        patcher = patch(_SESSION, _SearchableSession)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _import(self, kind=ReadingListSourceKind.UPLOAD, ref="a", **kwargs):
        return import_document(_document(), SourceSpec(kind=kind, ref=ref), **kwargs)

    def _tags_list(self) -> ReadingList:
        """Make a list from tags that Metron's arc would complete."""
        for number, comic in enumerate(self.comics[:2]):
            self.tag(comic, "Civil War", number)
        source, _ = IdentifierSource.objects.get_or_create(name="metron")
        identifier = Identifier.objects.create(
            source=source, id_type=IdentifierType.ARC.value, key="1"
        )
        StoryArc.objects.update(identifier=identifier)
        sync_tag_lists()
        return ReadingList.objects.get(name="Civil War")

    def test_lists(self) -> None:
        curated = self._import()
        private = self._import(
            ReadingListSourceKind.METRON_LIST, "1", user=self.admin, name="B"
        )
        add_reading_list_error("url", "x", "x")
        tags = self._tags_list()
        body = self.data("GET", _LISTS)
        assert body["errorCount"] == 1
        rows = {row["pk"]: row for row in body["lists"]}
        assert rows.keys() == {curated.pk, private.pk, tags.pk}
        assert rows[private.pk]["owner"]
        assert rows[curated.pk]["completeFrom"] is None
        assert rows[tags.pk]["completeFrom"].keys() == {"kind", "ref"}
        for pk, row in rows.items():
            assert self.data("GET", f"{_LISTS}/{pk}") == row

    def test_change_a_list(self) -> None:
        reading_list = self._import()
        ReadingList.objects.create(name="B", user=self.admin)
        suffix = f"{_LISTS}/{reading_list.pk}"
        body = self.data("PATCH", suffix, name="A", description="A", private=True)
        assert body == {"pk": reading_list.pk}
        self.ask("PATCH", suffix, _BAD_REQUEST, {"name": "B"})
        assert self.data("DELETE", suffix) == {"deleted": True}

    def test_sources(self) -> None:
        reading_list = self._import()
        self._import(ReadingListSourceKind.URL, "https://x.invalid/", into=reading_list)
        upload, url = (
            ReadingListSource.objects.filter(reading_list=reading_list)
            .order_by("rank")
            .values_list("pk", flat=True)
        )
        suffix = f"{_LISTS}/{reading_list.pk}/sources"
        assert self.data("PUT", suffix, order=[url, upload]) == {"pk": reading_list.pk}
        self.ask("PUT", suffix, _BAD_REQUEST, {"order": "x"})
        assert self.data("POST", f"{suffix}/{url}") == {"queued": 1}
        self.ask("POST", f"{suffix}/{upload}", _BAD_REQUEST)
        assert self.data("DELETE", f"{suffix}/{upload}") == {"listDeleted": False}
        assert self.data("DELETE", f"{suffix}/{url}") == {"listDeleted": True}

    def test_actions(self) -> None:
        lists = [
            self._tags_list(),
            self._import(),
            self._import(user=self.admin, name="B"),
        ]
        keys = {
            "refresh": {"queued"},
            "complete": {"queued"},
            "rematch": {"queued"},
            "recombine": {"queued"},
            "write": {"queued", "skipped"},
            "copy_global": {"copied"},
            "delete": {"deleted"},
        }
        pks = [reading_list.pk for reading_list in lists]
        suffix = f"{_LISTS}/{pks[-1]}"
        for action, expected in keys.items():
            with self.subTest(action=action):
                body = self.data("POST", f"{suffix}/{action}")
                assert body.keys() == expected
                body = self.data("POST", f"{_LISTS}/bulk", action=action, pks=pks)
                assert body.keys() == expected
        self.ask("POST", f"{_LISTS}/{self._import().pk}/x", _BAD_REQUEST)

    def test_combine(self) -> None:
        primary, other = self._tags_list(), self._import(name="Civil War!")
        (pair,) = self.data("GET", f"{_LISTS}/suggestions")["suggestions"]
        assert {pair["pk"], pair["otherPk"]} == {primary.pk, other.pk}
        pks = {"primary": primary.pk, "others": [other.pk]}
        result = self.data("POST", f"{_LISTS}/combine", dryRun=True, **pks)
        assert [only["pk"] for only in result["onlyIn"]] == [primary.pk, other.pk]
        body = self.data("POST", f"{_LISTS}/combine", **pks)
        assert body == {"pk": primary.pk}
        assert self.data("GET", f"{_LISTS}/suggestions") == {"suggestions": []}
        self.ask(
            "POST",
            f"{_LISTS}/combine",
            _BAD_REQUEST,
            {"primary": primary.pk, "others": [primary.pk]},
        )

    def test_series_mappings(self) -> None:
        series = Series.objects.get()
        for number, start_year in enumerate((2006, None)):
            Series.objects.update(start_year=start_year)
            ReadingListSeriesMapping.objects.create(
                series_key=str(number), year=number, series=series
            )
            mappings = self.data("GET", f"{_LISTS}/series-mappings")["mappings"]
            assert mappings[0]["year"] is None
            assert mappings[0]["series"]["startYear"] == start_year
        self.ask(
            "POST",
            f"{_LISTS}/series-mappings",
            _NOT_FOUND,
            {"list": self._import().pk, "entry": _NO_PK, "series": series.pk},
        )
        for mapping, deleted in ((mappings[0], 1), (mappings[0], 0)):
            suffix = f"{_LISTS}/series-mappings?pk={mapping['pk']}"
            assert self.data("DELETE", suffix) == {"deleted": deleted}
        body = self.data("DELETE", f"{_LISTS}/series-mappings", pk=mappings[1]["pk"])
        assert body == {"deleted": 1}

    def test_errors(self) -> None:
        assert self.data("GET", f"{_LISTS}/errors") == []
        add_reading_list_error("url", "x", "x")
        (error,) = self.data("GET", f"{_LISTS}/errors")
        assert error["createdAt"]
        assert self.data("DELETE", f"{_LISTS}/errors") == {"cleared": True}

    def test_abort(self) -> None:
        assert self.data("POST", f"{_LISTS}/abort").keys() == {"detail"}
        self.put.assert_called_once()

    def test_search(self) -> None:
        self._import(ReadingListSourceKind.CATALOG, "c.cbl")
        suffix = f"{_LISTS}/search"
        for query in ("", "?q=c"):
            rows = self.data("GET", f"{suffix}{query}")["results"]
            assert [row["imported"] for row in rows] == [False, True]
        for query in ("", "&q=a"):
            rows = self.data("GET", f"{suffix}?source=metron{query}")["results"]
            assert [row["rating"] for row in rows] == [4.5, None]
            assert [row["private"] for row in rows] == [bool(query)] * 2
        self.ask("GET", f"{suffix}?source=metron&curator=x", _BAD_REQUEST)

    def test_preview(self) -> None:
        self._tags_list()
        sources = [
            {"kind": "catalog", "ref": "c.cbl", "sha": "2"},
            {"kind": "url", "ref": "https://x.invalid/broken"},
            {"kind": "metron_list", "ref": "1", "name": "A", "count": 3},
            {"kind": "metron_arc", "ref": "1"},
        ]
        full, error, counted, bare = self.data(
            "POST", f"{_LISTS}/preview", sources=sources
        )["cards"]
        assert full["suggestions"]
        assert error.keys() == {"kind", "ref", "name", "error"}
        assert [counted["count"], bare["count"]] == [3, None]
        body = self.data(
            "POST",
            f"{_LISTS}/import",
            _ACCEPTED,
            items=[{"token": full["token"]}, {"kind": "metron_list", "ref": "1"}],
        )
        assert body == {"queued": 1, "fetching": 1}

    def test_preview_an_upload(self) -> None:
        uploads = [
            SimpleUploadedFile("a.cbl", _CBL.encode()),
            SimpleUploadedFile("b.cbl", b"x"),
        ]
        response = self.client.post(f"{_ADMIN}{_LISTS}/preview", {"files": uploads})
        assert response.status_code == _OK
        full, error = response.json()["data"]["cards"]
        assert full["token"]
        assert error["error"]
