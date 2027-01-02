"""
What the metadata and tagging area sends, in the shapes no other test gets.

:mod:`tests.api_schema_check` holds every response here against the API schema,
so these tests only have to ask, and to show that the answer was the one meant.
Nothing here reaches an online source: the tasks go to a mocked queue.
"""

import json
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final, override
from unittest.mock import patch

from comicbox.formats.base.online.profile import Candidate, CandidateSummary
from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import TestCase

from codex.choices.admin import AdminFlagChoices
from codex.librarian.onlinetag.session_cache import (
    set_active_scan_id,
    set_pending_prompts,
)
from codex.librarian.onlinetag.session_snapshot import (
    build_snapshot,
    set_resume_state,
    set_snapshot,
)
from codex.librarian.onlinetag.session_state import SessionState, serialize_prompt
from codex.librarian.onlinetag.tasks import OnlineTagAbortTask
from codex.librarian.scribe.tagwrite_errors import add_tag_write_error
from codex.models import (
    AgeRating,
    Character,
    Comic,
    ComicboxTaggingDefaults,
    Credit,
    CreditPerson,
    CreditRole,
    ReadingList,
    ReadingListEntry,
    Reprint,
    Series,
    StoryArc,
    StoryArcNumber,
    Volume,
)
from codex.models.identifier import Identifier, IdentifierSource, IdentifierType
from tests.api_key_fixtures import set_flag
from tests.onlinetag_session_fakes import double
from tests.test_reading_lists import ReadingListFixture

_ADMIN: Final = "/api/v4/admin"
_JSON: Final = "application/json"
_PW: Final = "test-pw-hush-S106"
_OK: Final = 200
_ACCEPTED: Final = 202
_BAD_REQUEST: Final = 400
_FORBIDDEN: Final = 403
_NOT_FOUND: Final = 404
_CONFLICT: Final = 409
_NO_PK: Final = 999_999
_ISSUE_URL: Final = "https://comicvine.gamespot.com/x/4000-1/"
_TAGGING: Final = (
    ("POST", "/identifier-url"),
    ("GET", "/tag-prompts"),
    ("POST", "/tag-prompts/fp"),
    ("POST", "/tag-prompts/skip-all"),
    ("GET", "/tag-sessions"),
    ("DELETE", "/tag-sessions/sid"),
    ("POST", "/tag-sessions/dismiss"),
    ("POST", "/tag-sessions/resume"),
    ("GET", "/tag-sessions/snapshot"),
    ("POST", "/tag-sessions/start"),
    ("POST", "/tag-write"),
    ("GET", "/tag-write/errors"),
    ("DELETE", "/tag-write/errors"),
    ("POST", "/tag-write/preflight"),
    ("GET", "/tagging-defaults"),
    ("PUT", "/tagging-defaults"),
    ("POST", "/tagging-defaults/validate"),
)
# Those that read their input with a serializer that needs something.
_NEED_INPUT: Final = (
    "/identifier-url",
    "/tag-prompts/fp",
    "/tag-sessions/start",
    "/tag-write",
    "/tag-write/preflight",
)
# The last run's rate limits, as comicbox reports them.
_BUDGETS: Final = {
    "metron": {"sustained": {"limit": 5000, "remaining": 4987}},
    "comicvine": {"issues": {"limit": 200, "remaining": 197}},
}


class TaggingAreaTests(TestCase):
    """What an admin is told of tagging."""

    @override
    def setUp(self) -> None:
        for name in ("default", "tagging"):
            caches[name].clear()
        ComicboxTaggingDefaults.objects.update_or_create(
            pk=1, defaults={"metron_key": "m"}
        )
        admin = User.objects.create_user(username="admin", password=_PW, is_staff=True)
        self.client.force_login(admin)
        patcher = patch("codex.views.admin.onlinetag.LIBRARIAN_QUEUE")
        self.queue = patcher.start()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.addCleanup(patcher.stop)

    def _ask(self, method: str, suffix: str, status_code: int = _OK, **data) -> Any:
        """Request something of tagging."""
        response = self.client.generic(
            method,
            f"{_ADMIN}{suffix}",
            data=json.dumps(data) if method in {"POST", "PUT"} else "",
            content_type=_JSON,
        )
        assert response.status_code == status_code, response.content
        return response.json()

    def test_only_admins(self) -> None:
        self.client.logout()
        for method, suffix in _TAGGING:
            with self.subTest(method=method, suffix=suffix):
                body = self._ask(method, suffix, _FORBIDDEN)
                assert body["data"] is None
                assert body["errors"][0]["status"] == str(_FORBIDDEN)

    def test_missing_input(self) -> None:
        for suffix in _NEED_INPUT:
            with self.subTest(suffix=suffix):
                body = self._ask("POST", suffix, _BAD_REQUEST)
                assert body["data"] is None
                assert body["errors"][0]["status"] == str(_BAD_REQUEST)

    def test_an_identifier_url(self) -> None:
        body = self._ask("POST", "/identifier-url", url=_ISSUE_URL)
        assert body["data"] == {"source": "comicvine", "idType": "issue", "key": "1"}
        self._ask("POST", "/identifier-url", _BAD_REQUEST, url="https://x.invalid/")

    def test_the_active_scan(self) -> None:
        assert self._ask("GET", "/tag-sessions")["data"] == {"sessionId": None}
        set_active_scan_id("sid")
        assert self._ask("GET", "/tag-sessions")["data"] == {"sessionId": "sid"}

    def test_a_pause(self) -> None:
        body = self._ask("DELETE", "/tag-sessions/sid", _ACCEPTED)
        assert body["data"].keys() == {"detail"}
        self.queue.put.assert_called_once_with(OnlineTagAbortTask(session_id="sid"))

    def test_a_resume_during_a_scan(self) -> None:
        set_active_scan_id("sid")
        set_resume_state({}, [1])
        self._ask("POST", "/tag-sessions/resume", _CONFLICT)
        self.queue.put.assert_not_called()

    def test_no_snapshot(self) -> None:
        body = self._ask("GET", "/tag-sessions/snapshot")
        assert body["data"] == {"snapshot": None}

    def _snapshot(self, **keys) -> dict[str, Any]:
        """Store what a scan of five comics writes, and get what is served."""
        matched, held, live, answered, queued = (Path(f"/c/{n}") for n in range(1, 6))
        session = SimpleNamespace(rate_limit_status=lambda: _BUDGETS)
        state = SessionState(
            session=double(session), sources=("metron", "comicvine", "versedb")
        )
        state.path_to_pk = {
            path: pk
            for pk, path in enumerate((matched, held, live, answered, queued), 1)
        }
        state.stats.written_paths.add(matched)
        state.stats.source_status_by_path[matched] = {"metron": "matched"}
        state.stats.hold(held, ("metron",))
        state.stats.no_change_paths.add(answered)
        state.live.path, state.live.source = live, "metron"
        set_active_scan_id("sid")
        snapshot = build_snapshot(
            state,
            session_id="sid",
            active=True,
            eta_epoch=9.5,
            source_retry_at={"comicvine": 9.5},
            now_epoch=1.0,
        )
        set_snapshot({**snapshot, **keys})
        return self._ask("GET", "/tag-sessions/snapshot")["data"]["snapshot"]

    def test_a_snapshot(self) -> None:
        with patch(
            "codex.views.admin.onlinetag.get_resolved_outcomes",
            return_value={4: {"status": "user_skipped", "sources": {}}},
        ):
            snapshot = self._snapshot()
        statuses = {comic["pk"]: comic["status"] for comic in snapshot["comics"]}
        assert statuses == {
            1: "matched",
            2: "error",
            3: "in_flight",
            4: "user_skipped",
            5: "queued",
        }
        metron, comicvine, versedb = snapshot["sources"]
        assert metron["budgetWindow"] == "day"
        assert metron["retryAtEpoch"] is None
        assert comicvine["budgetWindow"] == "hour"
        assert comicvine["rateLimited"]
        assert versedb["sustainedLimit"] is None
        assert snapshot["held"] == {"count": 1, "sources": ["metron"]}

    def _prompt(self, pk: int, **summary) -> dict[str, Any]:
        """Return the prompt that a scan stores for a comic."""
        about = CandidateSummary(
            series="S",
            issue="1",
            year=None,
            publisher=None,
            page_count=None,
            cover_url=None,
            variant_label=None,
            **summary,
        )
        candidate = Candidate(source="metron", issue_id=7, summary=about, score=0.9)
        deferred = SimpleNamespace(
            fingerprint=f"fp{pk}",
            source="metron",
            match="auto",
            candidates=[candidate],
        )
        comic = {
            "pk": pk,
            "path": f"/c/{pk}.cbz",
            "tagged_by": ["comicvine"],
            "tagged_ids": {"comicvine": 8},
        }
        return serialize_prompt(
            deferred,
            [comic],
            ("COMIC_INFO",),
            delete_original=False,
            rename=False,
            source_order=("metron", "comicvine"),
        )

    def test_prompts(self) -> None:
        bare = self._prompt(1)
        full = self._prompt(
            2,
            alt_series=("T",),
            volume=2,
            series_start_year=2016,
            series_publisher="P",
            series_issue_count=85,
            series_type="Ongoing",
            issue_title="One",
            issue_summary="Two.",
        )
        full["requeued"] = True
        set_pending_prompts({"fp1": bare, "fp2": full})
        prompts = self._ask("GET", "/tag-prompts")["data"]["prompts"]
        assert prompts[0]["candidates"][0]["summary"]["seriesType"] is None
        assert prompts[1]["candidates"][0]["summary"]["seriesType"] == "Ongoing"
        # The library has neither comic.
        assert [prompt["fileCover"] for prompt in prompts] == [None, None]

    def test_write_errors(self) -> None:
        assert self._ask("GET", "/tag-write/errors")["data"] == []
        add_tag_write_error("/c/1.cbr", "refused")
        add_tag_write_error("/c/2.cbr", "refused", twin_pk=3)
        errors = self._ask("GET", "/tag-write/errors")["data"]
        assert errors[0]["twinName"] is None
        assert "twinPk" not in errors[1]

    def test_the_defaults(self) -> None:
        body = self._ask("PUT", "/tagging-defaults", comicvineUrl="https://x.invalid/")
        defaults = self._ask("GET", "/tagging-defaults")["data"]
        assert defaults == body["data"]
        assert defaults["configuredSources"] == ["metron"]
        assert not [key for key in defaults if key.endswith("Key")]
        self._ask("PUT", "/tagging-defaults", _BAD_REQUEST, defaultFormats=[])


class MetadataAreaTests(ReadingListFixture):
    """What the metadata dialog is told of every kind of selection."""

    @override
    def setUp(self) -> None:
        super().setUp()
        admin = User.objects.create_user(username="admin", password=_PW, is_staff=True)
        self.client.force_login(admin)
        self.comic = self.comics[0]  # pyright: ignore[reportUninitializedInstanceVariable]

    def _get(self, collection: str, *pks: int, status_code: int = _OK) -> Any:
        """Get a selection's metadata; of a whole collection with no pks."""
        parents = f"/{','.join(map(str, pks))}" if pks else ""
        url = f"/api/v4/browse/{collection}{parents}/metadata"
        response = self.client.get(url, {"filters": "{}", "search": ""})
        assert response.status_code == status_code, response.content
        return response.json()["data"]

    def _selections(self) -> dict[str, int]:
        """One of every collection, by its route."""
        comic = self.comic
        for each in self.comics:
            each.folders.add(each.parent_folder)
        reading_list = ReadingList.objects.create(name="L")
        ReadingListEntry.objects.create(reading_list=reading_list, comic=comic)
        return {
            "publishers": comic.publisher_id,
            "imprints": comic.imprint_id,
            "series": comic.series_id,
            "volumes": comic.volume_id,
            "folders": comic.parent_folder_id,
            "arcs": reading_list.pk,
            "comics": comic.pk,
        }

    def test_every_collection(self) -> None:
        for collection, pk in self._selections().items():
            with self.subTest(collection=collection):
                data = self._get(collection, pk)
                assert data["ids"] == [pk]
                is_comic = collection == "comics"
                assert ("fileName" in data) is is_comic
                assert ("childCount" in data) is not is_comic

    def test_a_whole_collection(self) -> None:
        for collection in self._selections():
            with self.subTest(collection=collection):
                data = self._get(collection)
                # The first of them, whatever else there is.
                assert data["ids"] == [data["pk"]]

    def test_nothing(self) -> None:
        for collection in self._selections():
            with self.subTest(collection=collection):
                self._get(collection, _NO_PK, status_code=_NOT_FOUND)

    def _disagree(self) -> dict[str, int]:
        """Put a comic that shares nothing in every collection but the volume."""
        selections = self._selections()
        comic = self.comic
        series = Series.objects.create(
            name="Z",
            publisher=comic.publisher,
            imprint=comic.imprint,
            start_year=1999,
            volume_count=2,
            summary="Z",
            status="ended",
        )
        volume = Volume.objects.create(
            name=None,
            publisher=comic.publisher,
            imprint=comic.imprint,
            series=series,
        )
        path = Path(comic.path).with_name("z.pdf")
        path.touch()
        other = Comic.objects.create(
            library=self.library,
            path=path,
            name="Z",
            issue_suffix="z",
            summary="Z",
            notes="Z",
            language=None,
            year=1999,
            publisher=comic.publisher,
            imprint=comic.imprint,
            series=series,
            volume=volume,
            parent_folder=comic.parent_folder,
            file_type="PDF",
            size=2,
            page_count=2,
            urls=["https://x.invalid/"],
        )
        other.folders.add(other.parent_folder)
        ReadingListEntry.objects.create(
            reading_list_id=selections["arcs"], comic=other, position=1
        )
        return {**selections, "other": other.pk, "other volume": volume.pk}

    def test_comics_that_disagree(self) -> None:
        selections = self._disagree()
        for collection in ("publishers", "imprints", "folders", "arcs"):
            with self.subTest(collection=collection):
                data = self._get(collection, selections[collection])
                for key in ("seriesStatus", "seriesSummary", "issueSuffix", "urls"):
                    assert key not in data
                assert data["name"] is None
                assert data["summary"] is None
                assert data["createdAt"] is None
        # Comics send the first one's own, and the counts that only one has.
        data = self._get("comics", selections["comics"], selections["other"])
        assert "seriesSummary" not in data
        assert data["seriesVolumeCount"] is None
        assert data["name"] == self.comic.name

    def test_a_volume_without_a_number(self) -> None:
        pk = self._disagree()["other volume"]
        data = self._get("volumes", pk)
        assert data["volumeList"] == [{"ids": [pk], "name": None, "numberTo": None}]
        assert data["sortName"] is None

    def _identifier(self, id_type: IdentifierType, url: str = "") -> Identifier:
        source, _ = IdentifierSource.objects.get_or_create(name="versedb")
        return Identifier.objects.create(
            source=source, id_type=id_type.value, key="1", url=url
        )

    def test_tags(self) -> None:
        """Tags have a url if they have an identifier, if only a blank one."""
        comic = self.comic
        bare = Character.objects.create(name="A")
        known = Character.objects.create(
            name="B", identifier=self._identifier(IdentifierType.CHARACTER)
        )
        comic.characters.add(bare, known)
        arc = StoryArc.objects.create(
            name="A",
            identifier=self._identifier(IdentifierType.ARC, "https://x.invalid/"),
        )
        comic.story_arc_numbers.add(
            StoryArcNumber.objects.create(story_arc=arc, number=1),
            StoryArcNumber.objects.create(
                story_arc=StoryArc.objects.create(name="B"), number=None
            ),
        )
        comic.credits.add(
            Credit.objects.create(
                person=CreditPerson.objects.create(name="A"),
                role=CreditRole.objects.create(name="Writer"),
                primary=True,
            ),
            Credit.objects.create(person=CreditPerson.objects.create(name="B")),
        )
        comic.reprints.add(Reprint.objects.create(series_name="A"))
        comic.identifiers.add(self._identifier(IdentifierType.ISSUE))
        comic.main_character = bare
        comic.age_rating = AgeRating.objects.create(name="A")
        comic.save()

        data = self._get("comics", comic.pk)

        assert ["url" in tag for tag in data["characters"]] == [False, True]
        assert [tag.get("url") for tag in data["storyArcNumbers"]] == [
            "https://x.invalid/",
            None,
        ]
        assert data["credits"].keys() == {"Writer", "Other"}
        assert data["identifiers"][0]["displayName"] == "VerseDB"
        assert "url" not in data["reprints"][0]
        assert "url" not in data["mainCharacter"]

    def test_a_list_of_missing_issues(self) -> None:
        reading_list = ReadingList.objects.create(name="L")
        ReadingListEntry.objects.create(
            reading_list=reading_list, series_name="S", issue="1"
        )
        self._get("arcs", reading_list.pk, status_code=_NOT_FOUND)

    def test_the_library_stays_private(self) -> None:
        """Nobody is sent the library, and only staff its folder on the server."""
        selections = self._selections()
        set_flag(AdminFlagChoices.NON_USERS, on=True)
        user = User.objects.create_user(username="reader", password=_PW)
        staff = User.objects.get(username="admin")
        viewers = {"staff": staff, "user": user, "visitor": None}
        for (viewer, login), folder_view, (collection, pk), parents in product(
            viewers.items(), (True, False), selections.items(), (True, False)
        ):
            with self.subTest(
                viewer=viewer,
                folder_view=folder_view,
                collection=collection,
                parents=parents,
            ):
                set_flag(AdminFlagChoices.FOLDER_VIEW, on=folder_view)
                self.client.logout()
                if login:
                    self.client.force_login(login)
                data = self._get(collection, *([pk] if parents else []))
                assert "library" not in data
                if viewer != "staff":
                    assert self.library.path not in json.dumps(data)
