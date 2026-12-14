"""
Unit tests for a scan run by the online tagging session manager.

``run_session`` runs Pass 1 and persists ambiguous matches as deferred
prompts, then returns without blocking. Answering those prompts is covered by
``test_onlinetag_prompt_resolution``; credential assembly by
``test_onlinetag_credentials``.
"""

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Final
from unittest.mock import patch

import pytest
from comicbox.events import (
    AutoWritten,
    FileFinished,
    RateLimited,
    SearchCompleted,
    SearchStarted,
)
from comicbox.formats.comicbox.schema import IDENTIFIERS_KEY
from comicbox.identifiers import ID_KEY_KEY
from comicbox.online_session import Prompts
from loguru import logger

from codex.librarian.onlinetag.session_cache import (
    get_active_scan_id,
    get_pending_prompts,
)
from codex.librarian.onlinetag.session_state import SessionState
from codex.librarian.onlinetag.tasks import BulkOnlineTagTask
from codex.models import (
    Comic,
    ComicboxTaggingDefaults,
    Identifier,
    IdentifierSource,
)
from tests.onlinetag_session_fakes import (
    FETCH_TARGET,
    PATCH_TARGET,
    FakeDP,
    FakePassRunner,
    FakeSession,
    OnlineTagSessionTestCase,
    double,
    make_comic,
)


class OnlineTagScanTests(OnlineTagSessionTestCase):
    """run_session persists prompts non-blockingly and never re-searches."""

    def _no_op_pass(self) -> None:
        """Stub out Pass 1: only the steps around it are under test."""
        self.manager._pass_runner = double(FakePassRunner())  # noqa: SLF001

    @staticmethod
    def _add_issue_id(comic: Comic, source_name: str, key: str) -> None:
        """Attach a stored issue-level identifier to ``comic``."""
        source, _ = IdentifierSource.objects.get_or_create(name=source_name)
        identifier = Identifier.objects.create(source=source, id_type="comic", key=key)
        comic.identifiers.add(identifier)

    @staticmethod
    def _configure_comicvine() -> None:
        """Give Comic Vine a key so the prepass doesn't drop it unconfigured."""
        ComicboxTaggingDefaults.objects.filter(pk=1).update(comicvine_key="cv")

    def _capture_search_paths(self, captured: list) -> None:
        """Make the (mocked) search pass record the comics it's handed."""
        self.manager._pass_runner = double(  # noqa: SLF001
            FakePassRunner(lambda _state, paths, **_kw: captured.extend(paths))
        )

    def test_run_session_persists_prompts_and_returns(self) -> None:
        comic = make_comic()
        comic_path = Path(comic.path)
        FakeSession.deferred = [FakeDP(comic_path, "fp1", "metron")]
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-1",
            sources=("metron",),
            mode="auto",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        prompts = get_pending_prompts()
        assert "fp1" in prompts
        assert prompts["fp1"]["pk"] == comic.pk
        # The scan released its marker (non-blocking; nothing lingers in-flight).
        assert get_active_scan_id() == ""

    def test_run_session_passes_source_order_to_session(self) -> None:
        """The task's source order (run priority) reaches OnlineSession verbatim."""
        comic = make_comic()
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-order",
            sources=("comicvine", "metron"),
            mode="auto",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert FakeSession.last_kwargs["sources"] == ("comicvine", "metron")

    def test_run_session_identifies_codex_to_the_sources(self) -> None:
        """
        Metron's operators can tell codex from a CLI thread pool.

        A bare ``comicbox/5.1.1`` in the User-Agent cannot, and the two pace
        their requests differently — which is exactly the question that could
        not be answered from the server side in comicbox#207.
        """
        comic = make_comic()
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-ua",
            sources=("metron",),
            mode="auto",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert FakeSession.last_kwargs["client_name"] == "codex"

    def test_run_session_prefetches_stored_id_and_skips_search(self) -> None:
        """A comic with a stored issue id is fetched by id, not searched."""
        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        searched: list = []
        self._capture_search_paths(searched)
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-prefetch",
            sources=("metron",),
            mode="auto",
        )
        captured_fetch: dict = {}

        def _fake_fetch(path, source, issue_id, _credentials, **_kwargs):  # noqa: ARG001
            captured_fetch.update(source=source, issue_id=issue_id)
            return {"series": "X"}

        with patch(PATCH_TARGET, FakeSession), patch(FETCH_TARGET, _fake_fetch):
            self.manager.run_session(task)

        # Fetched directly by the stored id (numeric), never searched.
        assert captured_fetch == {"source": "metron", "issue_id": 123495}
        assert searched == []
        writes = self.write_tasks()
        assert len(writes) == 1
        assert writes[0].per_comic_patches == {comic.pk: {"series": "X"}}

    def test_run_session_unresolved_stored_id_falls_back_to_search(self) -> None:
        """A stored id that doesn't resolve leaves the comic for the search pass."""
        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        searched: list = []
        self._capture_search_paths(searched)
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-fallback",
            sources=("metron",),
            mode="auto",
        )

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(FETCH_TARGET, lambda *_a, **_k: None),
        ):
            self.manager.run_session(task)

        assert not self.write_tasks()
        assert searched == [Path(comic.path)]

    def test_run_session_passes_pinned_ids_to_session(self) -> None:
        """A pinned id per source reaches OnlineSession, which fetches it."""
        comic = make_comic()
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-pinned",
            sources=("metron", "comicvine"),
            mode="auto",
            ids={"metron": 12345},
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert FakeSession.last_kwargs["ids"] == {"metron": 12345}

    def test_run_session_pinned_ids_bypass_the_stored_id_prepass(self) -> None:
        """
        A pinned request keeps its comic in the session instead of prefetching.

        The prepass drops what it fetches out of the search set, which would
        leave the unpinned sources with nothing to search — the pinned and
        searched sources have to resolve in the same lookup to merge.
        """
        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        searched: list = []
        self._capture_search_paths(searched)
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-pinned-prepass",
            sources=("metron", "comicvine"),
            mode="auto",
            ids={"comicvine": 456},
        )
        fetch_calls: list = []

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(FETCH_TARGET, lambda *a, **_k: fetch_calls.append(a)),
        ):
            self.manager.run_session(task)

        assert fetch_calls == []
        assert searched == [Path(comic.path)]
        assert not self.write_tasks()

    def test_run_session_pinned_ids_land_in_resume_params(self) -> None:
        """A paused pinned session resumes still pinned."""
        comic = make_comic()
        captured: list = []
        self.manager._pass_runner = double(  # noqa: SLF001
            FakePassRunner(
                lambda state, *_a, **_k: captured.append(state.resume_params)
            )
        )
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-pinned-resume",
            sources=("metron",),
            mode="auto",
            ids={"metron": 12345},
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert captured
        assert captured[0]["ids"] == {"metron": 12345}

    def test_run_session_rematch_searches_past_a_stored_id(self) -> None:
        """
        Under rematch a comic with a stored id is searched, not prefetched.

        The search session is told too, so comicbox skips its own stored-id
        fast path.
        """
        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        searched: list = []
        self._capture_search_paths(searched)
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-rematch",
            sources=("metron",),
            mode="auto",
            rematch=True,
        )
        fetch_calls: list = []

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(FETCH_TARGET, lambda *a, **_k: fetch_calls.append(a)),
        ):
            self.manager.run_session(task)

        assert fetch_calls == []
        assert searched == [Path(comic.path)]
        assert FakeSession.last_kwargs["rematch"] is True

    def test_run_session_rematch_lands_in_resume_params(self) -> None:
        """A paused rematch run resumes still searching past stored ids."""
        comic = make_comic()
        captured: list = []
        self.manager._pass_runner = double(  # noqa: SLF001
            FakePassRunner(
                lambda state, *_a, **_k: captured.append(state.resume_params)
            )
        )
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-rematch-resume",
            sources=("metron",),
            mode="auto",
            rematch=True,
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert captured
        assert captured[0]["rematch"] is True

    def test_run_session_without_rematch_trusts_stored_ids(self) -> None:
        """The default run leaves comicbox's stored-id fast path on."""
        comic = make_comic()
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-no-rematch",
            sources=("metron",),
            mode="auto",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert FakeSession.last_kwargs["rematch"] is False

    def test_a_rematch_runs_prompt_records_it(self) -> None:
        """Its answer must replay under rematch too, so the prompt says so."""
        comic = make_comic()
        FakeSession.deferred = [FakeDP(Path(comic.path), "fp1", "metron")]
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-rematch-prompt",
            sources=("metron",),
            mode="auto",
            rematch=True,
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert get_pending_prompts()["fp1"]["rematch"] is True

    def test_prefetch_keeps_comic_in_status_out_of_search_and_resume(self) -> None:
        """A prefetched comic shows as matched yet is excluded from Resume."""
        from codex.librarian.onlinetag.session_snapshot import remaining_pks

        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        path = Path(comic.path)
        comic_paths = {comic.pk: path}
        state = SessionState(
            session=double(FakeSession()),
            path_to_pk={path: comic.pk},
            sources=("metron",),
        )
        credentials = self.manager._build_credentials()  # noqa: SLF001
        assert credentials is not None  # configured in setUp
        assert credentials.metron_key == "t"
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="s",
            sources=("metron",),
            mode="auto",
        )

        with patch(FETCH_TARGET, lambda *_a, **_k: {"series": "X"}):
            self.manager._prefetch_stored_ids(  # noqa: SLF001
                state, comic_paths, task, credentials
            )

        # Dropped from the search set, kept in the status map.
        assert comic_paths == {}
        assert state.path_to_pk == {path: comic.pk}
        # Counted complete + matched, and excluded from a Resume re-run.
        assert state.completed_comics == 1
        assert path in state.stats.written_paths
        # Attributed to the source whose stored id won it, so the status table
        # shows Matched in that column instead of an unexplained blank row.
        assert state.stats.matched_source_by_path[path] == ["metron"]
        assert state.stats.source_status_by_path[path] == {"metron": "matched"}
        assert remaining_pks(state, set()) == []

    def test_prefetch_credits_every_source_that_merged(self) -> None:
        """
        A merged stored-id refresh credits both sources, not just the primary.

        Under merge-all the prepass pins every stored id and comicbox fetches
        them all into one record. Crediting the primary alone left the other
        source's column blank on a comic it had just refreshed — which the
        status table renders as an em-dash, reading as "never consulted".
        """
        self._configure_comicvine()
        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        self._add_issue_id(comic, "comicvine", "4000-4242")
        path = Path(comic.path)
        comic_paths = {comic.pk: path}
        state = SessionState(
            session=double(FakeSession()),
            path_to_pk={path: comic.pk},
            sources=("comicvine", "metron"),
        )
        credentials = self.manager._build_credentials()  # noqa: SLF001
        assert credentials is not None
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="s",
            sources=("comicvine", "metron"),
            mode="auto",
            merge_all_sources=True,
        )
        merged = {
            "series": "X",
            IDENTIFIERS_KEY: {
                "comicvine": {ID_KEY_KEY: "4000-4242"},
                "metron": {ID_KEY_KEY: "123495"},
            },
        }

        with patch(FETCH_TARGET, lambda *_a, **_k: merged):
            self.manager._prefetch_stored_ids(  # noqa: SLF001
                state, comic_paths, task, credentials
            )

        assert state.stats.source_status_by_path[path] == {
            "comicvine": "matched",
            "metron": "matched",
        }

    def test_prefetch_credits_only_the_ids_it_asked_for(self) -> None:
        """
        First-wins pins one source, so the other must stay blank.

        The comic still holds a stored id for the source that sat out, and an
        em-dash is the honest cell for a source this scan never fetched.
        """
        self._configure_comicvine()
        comic = make_comic()
        self._add_issue_id(comic, "comicvine", "4000-4242")
        self._add_issue_id(comic, "metron", "123495")
        path = Path(comic.path)
        comic_paths = {comic.pk: path}
        state = SessionState(
            session=double(FakeSession()),
            path_to_pk={path: comic.pk},
            sources=("comicvine", "metron"),
        )
        credentials = self.manager._build_credentials()  # noqa: SLF001
        assert credentials is not None
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="s",
            sources=("comicvine", "metron"),
            mode="auto",
        )
        # comicbox returns the comic's whole merged record, metron id and all.
        # Only the pinned source may be credited for this fetch.
        record = {
            "series": "X",
            IDENTIFIERS_KEY: {
                "comicvine": {ID_KEY_KEY: "4000-4242"},
                "metron": {ID_KEY_KEY: "123495"},
            },
        }

        with patch(FETCH_TARGET, lambda *_a, **_k: record):
            self.manager._prefetch_stored_ids(  # noqa: SLF001
                state, comic_paths, task, credentials
            )

        assert state.stats.source_status_by_path[path] == {"comicvine": "matched"}

    def test_prefetch_opens_the_status_row_and_names_its_source(self) -> None:
        """
        The rail's whole view of a re-tag is the prepass.

        Only the search pass used to open a status row, so a scan that
        resolved every comic from a stored id ran to completion with nothing
        in the rail at all — while the Tagging tab's table, published from
        the same loop, showed each lookup as it happened.
        """
        comic = make_comic()
        self._add_issue_id(comic, "metron", "123495")
        path = Path(comic.path)
        comic_paths = {comic.pk: path}
        state = SessionState(
            session=double(FakeSession()),
            path_to_pk={path: comic.pk},
            sources=("metron",),
        )
        credentials = self.manager._build_credentials()  # noqa: SLF001
        assert credentials is not None
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="s",
            sources=("metron",),
            mode="auto",
        )
        self.manager._pass_runner = double(FakePassRunner())  # noqa: SLF001

        with patch(FETCH_TARGET, lambda *_a, **_k: {"series": "X"}):
            self.manager._prefetch_stored_ids(  # noqa: SLF001
                state, comic_paths, task, credentials
            )

        status = self.manager._pass_runner.lookup_status  # noqa: SLF001
        assert status is not None
        assert status.total == 1
        assert status.complete == 1
        assert status.subtitle == "looking up on metron"

    def test_run_session_never_prompts_skips_persistence(self) -> None:
        comic = make_comic()
        comic_path = Path(comic.path)
        # An ambiguous match is available, but "never" must not persist it.
        FakeSession.deferred = [FakeDP(comic_path, "fp1", "metron")]
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-never",
            sources=("metron",),
            mode="auto",
            prompts_mode="never",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        # The session was built to skip inline rather than defer prompts.
        assert FakeSession.last_kwargs["defer_prompts"] is False
        # comicbox is told so, and skips without enriching candidates for a
        # prompt nobody will see.
        assert FakeSession.last_kwargs["prompts"] is Prompts.NEVER
        # No ambiguous match was queued for later resolution.
        assert get_pending_prompts() == {}
        assert get_active_scan_id() == ""

    def test_run_session_ask_prompts_lets_comicbox_prompt(self) -> None:
        comic = make_comic()
        FakeSession.deferred = []
        self._no_op_pass()
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-ask",
            sources=("metron",),
            mode="auto",
            prompts_mode="ask",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert FakeSession.last_kwargs["defer_prompts"] is True
        assert FakeSession.last_kwargs["prompts"] is Prompts.ASK

    def test_run_session_records_its_remainder_before_scanning(self) -> None:
        """A daemon killed mid-scan must still leave the batch resumable."""
        from codex.librarian.onlinetag.session_snapshot import get_resume_state

        comic = make_comic()
        captured: list = []

        def _capture(_state, _paths, **_kwargs) -> None:
            # Stand where a killed daemon would: the scan has started but no
            # publish has narrowed the descriptor yet.
            captured.append(get_resume_state())

        self.manager._pass_runner = double(FakePassRunner(_capture))  # noqa: SLF001
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-resume-seed",
            sources=("metron",),
            mode="auto",
        )

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(task)

        assert len(captured) == 1
        resume = captured[0]
        assert resume is not None
        assert resume["remaining_pks"] == [comic.pk]
        assert resume["params"]["sources"] == ["metron"]

    def test_run_session_logs_outcome_summary(self) -> None:
        comic = make_comic()
        comic_path = Path(comic.path)
        on_event = self.manager._on_event  # noqa: SLF001

        def _drive(_state, _paths, **_kwargs) -> None:
            # Stand in for comicbox emitting events as it tags the one comic.
            on_event(AutoWritten(path=comic_path, source="metron"))
            on_event(FileFinished(path=comic_path, outcome="written"))

        self.manager._pass_runner = double(FakePassRunner(_drive))  # noqa: SLF001
        task = BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-summary",
            sources=("metron",),
            mode="auto",
        )

        messages: list[str] = []
        sink_id = logger.add(messages.append, level="INFO", format="{message}")
        try:
            with patch(PATCH_TARGET, FakeSession):
                self.manager.run_session(task)
        finally:
            logger.remove(sink_id)

        summaries = [m for m in messages if "Online tag session finished" in m]
        assert len(summaries) == 1
        assert "matched 1 (metron 1)" in summaries[0]

    def test_mark_rate_limited_sets_retry_and_eta(self) -> None:
        """A rate-limit event arms the retry countdown and pushes eta out."""
        from codex.librarian.onlinetag.status import OnlineLookupStatus

        status = OnlineLookupStatus()
        state = SessionState(
            session=double(FakeSession()),
            match_mode="auto",
            sources=("comicvine",),
            total_comics=10,
            completed_comics=2,
        )
        event = RateLimited(source="comicvine", retry_after_seconds=30)

        self.manager._mark_rate_limited(status, state, event)  # noqa: SLF001

        assert status.subtitle == "rate limited by comicvine"
        assert status.retry_at is not None
        assert status.eta is not None
        # eta = wait + remaining work, so it's strictly later than the retry.
        assert status.eta > status.retry_at
        # The per-source mirror the status table's strip and Waiting cells read.
        retry_at = self.manager._pass_runner.source_retry_at  # noqa: SLF001
        assert retry_at == {"comicvine": status.retry_at.timestamp()}

    def test_exhausted_retry_budget_drops_the_countdown(self) -> None:
        """A giving-up source stops claiming a retry that will never come."""
        from codex.librarian.onlinetag.status import OnlineLookupStatus

        status = OnlineLookupStatus()
        state = SessionState(
            session=double(FakeSession()),
            match_mode="auto",
            sources=("comicvine",),
            total_comics=10,
            completed_comics=2,
        )
        self.manager._pass_runner.source_retry_at["comicvine"] = 1.0  # noqa: SLF001
        # comicbox emits a final RateLimited with no delay once the budget's out.
        event = RateLimited(source="comicvine", retry_after_seconds=None)

        self.manager._mark_rate_limited(status, state, event)  # noqa: SLF001

        assert status.retry_at is None
        assert self.manager._pass_runner.source_retry_at == {}  # noqa: SLF001

    def test_rate_limit_eta_accounts_for_merge_all_sources(self) -> None:
        """The stalled eta uses the same pacing model as the running one."""
        from codex.librarian.onlinetag.status import OnlineLookupStatus

        state = SessionState(
            session=double(FakeSession()),
            match_mode="auto",
            sources=("metron", "comicvine"),
            total_comics=10,
            completed_comics=2,
            merge_all_sources=True,
        )
        event = RateLimited(source="comicvine", retry_after_seconds=30)

        target = "codex.librarian.onlinetag.session_manager.estimate_seconds"
        with patch(target, return_value=0.0) as mocked:
            self.manager._mark_rate_limited(  # noqa: SLF001
                OnlineLookupStatus(), state, event
            )

        # Merge-all runs every source per comic, so omitting the flag would
        # under-estimate the work left and shrink the eta mid-wait.
        assert mocked.call_args.kwargs["merge_all_sources"] is True

    def test_source_outcome_event_releases_its_retry_countdown(self) -> None:
        """A source that reported an outcome is provably back at work."""
        self.manager._pass_runner.source_retry_at.update(  # noqa: SLF001
            {"comicvine": 1.0, "metron": 2.0}
        )

        self.manager._on_event(SearchCompleted(source="comicvine"))  # noqa: SLF001

        # Only the reporting source is released; metron's wait is its own.
        assert self.manager._pass_runner.source_retry_at == {"metron": 2.0}  # noqa: SLF001

    def test_search_started_does_not_release_a_retry_countdown(self) -> None:
        """SearchStarted fires before the request — the wait may be ongoing."""
        self.manager._pass_runner.source_retry_at["comicvine"] = 1.0  # noqa: SLF001

        self.manager._on_event(SearchStarted(source="comicvine"))  # noqa: SLF001

        assert self.manager._pass_runner.source_retry_at == {"comicvine": 1.0}  # noqa: SLF001

    def test_unmatched_scan_result_is_not_batched(self) -> None:
        """Pass-1 must not write a comic whose lookup applied nothing new."""
        from codex.librarian.onlinetag.tag_pass_runner import TagPassRunner

        path = Path("/c/a.cbz")
        state = double(SimpleNamespace(path_to_pk={path: 1}, collected_tags={}))
        batch: dict = {}
        unmatched = SimpleNamespace(
            path=path, tags={"series": "Existing"}, error=None, matched=False
        )
        TagPassRunner._store_result_tags(state, unmatched, batch, flush_writes=True)  # noqa: SLF001
        assert batch == {}

        matched = SimpleNamespace(
            path=path, tags={"series": "New"}, error=None, matched=True
        )
        TagPassRunner._store_result_tags(state, matched, batch, flush_writes=True)  # noqa: SLF001
        assert batch == {1: {"series": "New"}}


_COMICVINE_MODULE: Final = "comicbox.formats.comicvine_api.online_source"
_METRON_RELEASE_TARGET: Final = (
    "comicbox.formats.metron_api.online_source.close_shared_sessions"
)
_COMICVINE_RELEASE_TARGET: Final = f"{_COMICVINE_MODULE}.close_shared_sessions"


def _raise_scan_died(*_args, **_kwargs) -> None:
    """Stand in for a pass that dies mid-scan."""
    msg = "scan died"
    raise RuntimeError(msg)


class OnlineConnectionReleaseTests(OnlineTagSessionTestCase):
    """
    A scan hands back what its lookups opened when it finishes.

    Since mokkari 4.8.0 a Metron session keeps one pooled TLS connection
    open, and comicbox 5.2.1 releases Comic Vine's sockets, sqlite handle
    and rate-limit buckets the same way. Nothing in codex owns every
    session — the prompt applier and the explicit-id fetch build their
    own — so the release is process-wide, at the end of the task. The
    patch targets are the module attributes the ``sys.modules`` probe
    resolves.
    """

    def _no_op_pass(self) -> None:
        """Stub out Pass 1: only the release around it is under test."""
        self.manager._pass_runner = double(FakePassRunner())  # noqa: SLF001

    def _task(self, comic: Comic) -> BulkOnlineTagTask:
        return BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-release",
            sources=("metron",),
            mode="auto",
        )

    def test_a_finished_scan_releases_once(self) -> None:
        comic = make_comic()
        self._no_op_pass()

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(_METRON_RELEASE_TARGET) as release,
        ):
            self.manager.run_session(self._task(comic))

        release.assert_called_once_with()

    def test_the_release_comes_after_the_deferred_applies(self) -> None:
        """
        Order matters.

        The deferred applies run on this same thread inside the scan's
        ``finally`` and open their own sessions; releasing before them
        would only force a reconnect.
        """
        comic = make_comic()
        self._no_op_pass()
        order: list[str] = []

        with (
            patch(PATCH_TARGET, FakeSession),
            patch.object(
                type(self.manager),
                "_apply_deferred_resolutions",
                lambda *_args: order.append("apply"),
            ),
            patch(_METRON_RELEASE_TARGET, lambda: order.append("release")),
        ):
            self.manager.run_session(self._task(comic))

        assert order == ["apply", "release"]

    def test_a_scan_that_raises_still_releases(self) -> None:
        """The connections belong to the process, not to the scan."""
        comic = make_comic()
        runner = double(FakePassRunner())
        runner.collect_results = _raise_scan_died
        self.manager._pass_runner = runner  # noqa: SLF001

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(_METRON_RELEASE_TARGET) as release,
            pytest.raises(RuntimeError, match="scan died"),
        ):
            self.manager.run_session(self._task(comic))

        release.assert_called_once_with()

    def test_a_finished_scan_releases_both_sources(self) -> None:
        """
        Comic Vine is released alongside Metron.

        comicbox 5.2.1 gave Comic Vine a ``close_shared_sessions`` of its
        own; before it, only Metron's pooled connection came back and
        simyan's sockets, response-cache sqlite handle and rate-limit
        buckets were left to be finalized.
        """
        comic = make_comic()
        self._no_op_pass()

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(_METRON_RELEASE_TARGET) as metron_release,
            patch(_COMICVINE_RELEASE_TARGET) as comicvine_release,
        ):
            self.manager.run_session(self._task(comic))

        metron_release.assert_called_once_with()
        comicvine_release.assert_called_once_with()

    def test_a_source_the_task_never_loaded_is_not_released(self) -> None:
        """
        The ``sys.modules`` probe is the point, not an optimization.

        Reaching for the module by name means a Metron-only task never
        imports simyan just to call a no-op on an empty client cache.
        """
        comic = make_comic()
        self._no_op_pass()

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(_METRON_RELEASE_TARGET) as metron_release,
            patch(_COMICVINE_RELEASE_TARGET) as comicvine_release,
            patch.dict(sys.modules),
        ):
            # Patching imported it; a task that never touched Comic Vine
            # would not have.
            del sys.modules[_COMICVINE_MODULE]
            self.manager.run_session(self._task(comic))
            # Read inside the block: patch.dict puts the module back.
            reimported = _COMICVINE_MODULE in sys.modules

        metron_release.assert_called_once_with()
        comicvine_release.assert_not_called()
        # The assertion that fails a straight `import ... ; close()`
        # rewrite: that spelling re-imports simyan to call a no-op.
        assert not reimported


_VERSEDB_RELEASE_TARGET: Final = (
    "comicbox.formats.versedb_api.online_source.close_shared_sessions"
)


class VerseDBScanTests(OnlineTagSessionTestCase):
    """VerseDB runs through the same scan path as the other two sources."""

    def _no_op_pass(self) -> None:
        """Stub out Pass 1: only the steps around it are under test."""
        self.manager._pass_runner = double(FakePassRunner())  # noqa: SLF001

    @staticmethod
    def _task(comic: Comic, sources: tuple[str, ...]) -> BulkOnlineTagTask:
        return BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}),
            session_id="scan-versedb",
            sources=sources,
            mode="auto",
        )

    def test_a_versedb_only_install_builds_a_session(self) -> None:
        ComicboxTaggingDefaults.objects.update_or_create(
            pk=1, defaults={"metron_key": "", "versedb_key": "v"}
        )
        comic = make_comic()
        self._no_op_pass()

        with patch(PATCH_TARGET, FakeSession):
            self.manager.run_session(self._task(comic, ("versedb",)))

        assert FakeSession.last_kwargs["sources"] == ("versedb",)
        assert FakeSession.last_kwargs["credentials"].versedb_key == "v"

    def test_an_unkeyed_versedb_is_left_out_of_the_prepass(self) -> None:
        """A stored VerseDB id is not fetched without a key; the comic is searched."""
        comic = make_comic()
        source, _ = IdentifierSource.objects.get_or_create(name="versedb")
        identifier = Identifier.objects.create(
            source=source, id_type="comic", key="1215061"
        )
        comic.identifiers.add(identifier)
        searched: list = []
        self.manager._pass_runner = double(  # noqa: SLF001
            FakePassRunner(lambda _state, paths, **_kw: searched.extend(paths))
        )
        fetched: list = []

        def _fake_fetch(_path, source, issue_id, _credentials, **_kwargs):
            fetched.append((source, issue_id))
            return {"series": "X"}

        with patch(PATCH_TARGET, FakeSession), patch(FETCH_TARGET, _fake_fetch):
            self.manager.run_session(self._task(comic, ("metron", "versedb")))

        assert fetched == []
        assert searched == [Path(comic.path)]

    def test_a_keyed_versedb_fetches_its_stored_id(self) -> None:
        ComicboxTaggingDefaults.objects.filter(pk=1).update(versedb_key="v")
        comic = make_comic()
        source, _ = IdentifierSource.objects.get_or_create(name="versedb")
        identifier = Identifier.objects.create(
            source=source, id_type="comic", key="1215061"
        )
        comic.identifiers.add(identifier)
        self._no_op_pass()
        fetched: list = []

        def _fake_fetch(_path, source, issue_id, _credentials, **_kwargs):
            fetched.append((source, issue_id))
            return {"series": "X"}

        with patch(PATCH_TARGET, FakeSession), patch(FETCH_TARGET, _fake_fetch):
            self.manager.run_session(self._task(comic, ("versedb",)))

        assert fetched == [("versedb", 1215061)]

    def test_a_finished_scan_releases_versedb(self) -> None:
        """VerseDB's shared client is released with the others'."""
        ComicboxTaggingDefaults.objects.filter(pk=1).update(versedb_key="v")
        comic = make_comic()
        self._no_op_pass()

        with (
            patch(PATCH_TARGET, FakeSession),
            patch(_VERSEDB_RELEASE_TARGET) as versedb_release,
        ):
            self.manager.run_session(self._task(comic, ("versedb",)))

        versedb_release.assert_called_once_with()
