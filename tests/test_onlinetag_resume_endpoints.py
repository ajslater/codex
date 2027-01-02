"""Integration tests for the online-tag resume + dismiss endpoints."""

from http import HTTPStatus
from typing import Final, override
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import Client, TestCase

from codex.librarian.onlinetag.session_cache import (
    set_active_scan_id,
    set_pending_prompts,
)
from codex.librarian.onlinetag.session_snapshot import set_resume_state, set_snapshot
from codex.librarian.onlinetag.tasks import (
    BulkOnlineTagTask,
    OnlineTagDismissTask,
)
from codex.models import ComicboxTaggingDefaults

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_RESUME_URL: Final = "/api/v4/admin/tag-sessions/resume"
_DISMISS_URL: Final = "/api/v4/admin/tag-sessions/dismiss"
_QUEUE_TARGET: Final = "codex.views.admin.onlinetag.LIBRARIAN_QUEUE"

_PARAMS: Final = {
    "sources": ["metron", "comicvine"],
    "mode": "auto",
    "prompts_mode": "ask",
    "delete_original": False,
    "merge_all_sources": False,
    "ids": {},
}

# The tally of a scan that has looked nothing up.
_BATCH: Final = {
    "total": 0,
    "completed": 0,
    "matched": 0,
    "needs_review": 0,
    "no_match": 0,
    "error": 0,
    "queued": 0,
    "sources": ["metron"],
    "match_mode": "auto",
    "merge_all_sources": False,
    "eta_epoch": None,
}


def _v4(response):
    """Unwrap the v4 ``{data, meta, errors}`` envelope and return ``data``."""
    body = response.json()
    if isinstance(body, dict) and "data" in body and "meta" in body:
        return body["data"]
    return body


def _make_admin() -> User:
    return User.objects.create_user(
        username="tag_resume_admin",
        password=_TEST_PASSWORD,
        is_staff=True,
        is_superuser=True,
    )


class TagResumeAuthTestCase(TestCase):
    """The resume/dismiss endpoints require admin auth."""

    def test_anonymous_blocked(self) -> None:
        response = Client().post(_RESUME_URL)
        assert response.status_code == HTTPStatus.FORBIDDEN


class TagResumeTestCase(TestCase):
    """Resume rebuilds a scan from the stored resume descriptor."""

    @override
    def setUp(self) -> None:
        caches["default"].clear()
        caches["tagging"].clear()
        # Keys for the sources the descriptor names: a source without one
        # cannot resume.
        ComicboxTaggingDefaults.objects.update_or_create(
            pk=1, defaults={"metron_key": "m", "comicvine_key": "c"}
        )
        self.client = Client()
        self.client.force_login(_make_admin())

    def test_resume_enqueues_task_over_remaining_pks(self) -> None:
        remaining = [11, 22, 33]
        set_resume_state(_PARAMS, remaining)

        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_RESUME_URL)

        assert response.status_code == HTTPStatus.ACCEPTED
        data = _v4(response)
        assert data["comicCount"] == len(remaining)
        assert data["sessionId"]
        task = mocked_queue.put.call_args.args[0]
        assert isinstance(task, BulkOnlineTagTask)
        assert task.comic_pks == frozenset(remaining)
        # sources round-trips JSON as a list; the task carries a tuple.
        assert task.sources == ("metron", "comicvine")
        assert task.mode == "auto"
        assert task.prompts_mode == "ask"

    def test_resume_drops_params_from_an_older_codex(self) -> None:
        # A descriptor written before a knob was removed (auto_threshold,
        # dry_run) must still resume instead of raising TypeError on the task
        # constructor. An older descriptor also predates ``ids`` entirely.
        stale = {**_PARAMS, "auto_threshold": 0.85, "dry_run": False}
        del stale["ids"]
        set_resume_state(stale, [11])

        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_RESUME_URL)

        assert response.status_code == HTTPStatus.ACCEPTED
        task = mocked_queue.put.call_args.args[0]
        assert isinstance(task, BulkOnlineTagTask)
        assert task.comic_pks == frozenset([11])
        assert task.ids == {}
        assert task.rematch is False

    def test_resume_keeps_pinned_ids(self) -> None:
        """A paused pinned session resumes pinned; JSON string keys coerce back."""
        set_resume_state({**_PARAMS, "ids": {"metron": 12345}}, [11])

        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_RESUME_URL)

        assert response.status_code == HTTPStatus.ACCEPTED
        task = mocked_queue.put.call_args.args[0]
        assert task.ids == {"metron": 12345}

    def test_resume_keeps_rematch(self) -> None:
        """A paused rematch run resumes searching past stored ids."""
        set_resume_state({**_PARAMS, "rematch": True}, [11])

        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_RESUME_URL)

        assert response.status_code == HTTPStatus.ACCEPTED
        task = mocked_queue.put.call_args.args[0]
        assert task.rematch is True

    def test_resume_conflict_when_scan_active(self) -> None:
        set_resume_state(_PARAMS, [11])
        set_active_scan_id("live-scan")

        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_RESUME_URL)

        assert response.status_code == HTTPStatus.CONFLICT
        mocked_queue.put.assert_not_called()

    def test_resume_bad_request_when_nothing_to_resume(self) -> None:
        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_RESUME_URL)

        assert response.status_code == HTTPStatus.BAD_REQUEST
        mocked_queue.put.assert_not_called()

    def test_dismiss_enqueues_task(self) -> None:
        with patch(_QUEUE_TARGET) as mocked_queue:
            response = self.client.post(_DISMISS_URL)

        assert response.status_code == HTTPStatus.ACCEPTED
        task = mocked_queue.put.call_args.args[0]
        assert isinstance(task, OnlineTagDismissTask)


class TagSnapshotResumableTestCase(TestCase):
    """The snapshot's resumable flag must match what resume can actually do."""

    _SNAPSHOT_URL: Final = "/api/v4/admin/tag-sessions/snapshot"

    @override
    def setUp(self) -> None:
        caches["default"].clear()
        caches["tagging"].clear()
        ComicboxTaggingDefaults.objects.update_or_create(
            pk=1, defaults={"metron_key": "m", "comicvine_key": "c"}
        )
        self.client = Client()
        self.client.force_login(
            User.objects.create_user(
                username="tag_snapshot_admin",
                password=_TEST_PASSWORD,
                is_staff=True,
                is_superuser=True,
            )
        )

    @staticmethod
    def _stored_snapshot() -> None:
        """Freeze a paused-looking snapshot with unprocessed comics."""
        set_snapshot(
            {
                "session_id": "sid-x",
                "active": False,
                "resumable": True,
                "batch": {**_BATCH, "total": 2, "queued": 2},
                "sources": [],
                "comics": [
                    {"pk": 1, "path": "/c/1.cbz", "status": "queued"},
                    {"pk": 2, "path": "/c/2.cbz", "status": "queued"},
                ],
                "comic_count": 2,
                "shown_count": 2,
            }
        )

    def test_resumable_false_without_a_resume_descriptor(self) -> None:
        """A daemon killed mid-scan leaves queued rows but nothing to resume."""
        self._stored_snapshot()

        response = self.client.get(self._SNAPSHOT_URL)

        assert response.status_code == HTTPStatus.OK
        # The frozen flag said True; resume would 400, so the button must not
        # be offered.
        assert _v4(response)["snapshot"]["resumable"] is False

    def test_resumable_true_with_a_resume_descriptor(self) -> None:
        """A genuinely paused session still offers resume."""
        self._stored_snapshot()
        set_resume_state(_PARAMS, [1, 2])

        response = self.client.get(self._SNAPSHOT_URL)

        assert _v4(response)["snapshot"]["resumable"] is True
        # And resume really works, so the button never lies.
        with patch(_QUEUE_TARGET) as mocked_queue:
            resumed = self.client.post(_RESUME_URL)
        assert resumed.status_code == HTTPStatus.ACCEPTED
        mocked_queue.put.assert_called_once()


class TagSnapshotSeriesReviewTestCase(TestCase):
    """
    Every comic a series-level prompt covers reads as needing review.

    Comicbox raises one question per series, so a snapshot that only marked
    the prompt's representative left the other issues showing "no match"
    while the batch tally still counted them under "need review" — rows the
    admin could see were stuck but had no Review button to press.
    """

    _SNAPSHOT_URL: Final = "/api/v4/admin/tag-sessions/snapshot"
    _SERIES_COMICS: Final = 2

    @override
    def setUp(self) -> None:
        caches["default"].clear()
        caches["tagging"].clear()
        self.client = Client()
        self.client.force_login(
            User.objects.create_user(
                username="tag_series_review_admin",
                password=_TEST_PASSWORD,
                is_staff=True,
                is_superuser=True,
            )
        )

    def test_every_comic_of_the_prompt_reads_as_needing_review(self) -> None:
        set_snapshot(
            {
                "session_id": "sid-series",
                "active": False,
                "batch": {**_BATCH, "total": 2, "completed": 2, "no_match": 2},
                "sources": [],
                "comics": [
                    {"pk": 1, "path": "/c/1.cbz", "status": "no_match"},
                    {"pk": 2, "path": "/c/2.cbz", "status": "no_match"},
                ],
                "comic_count": 2,
                "shown_count": 2,
            }
        )
        set_pending_prompts(
            {
                "fp1": {
                    "fingerprint": "fp1",
                    "pk": 1,
                    "path": "/c/1.cbz",
                    "source": "metron",
                    "comics": [
                        {"pk": 1, "path": "/c/1.cbz"},
                        {"pk": 2, "path": "/c/2.cbz"},
                    ],
                }
            }
        )

        snapshot = _v4(self.client.get(self._SNAPSHOT_URL))["snapshot"]

        by_pk = {comic["pk"]: comic for comic in snapshot["comics"]}
        assert by_pk[1]["status"] == "needs_review"
        assert by_pk[2]["status"] == "needs_review"
        assert by_pk[2]["sourceStatuses"]["metron"] == "needs_review"
        assert snapshot["batch"]["needsReview"] == self._SERIES_COMICS
