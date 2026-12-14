"""
Answering a match prompt with issue ids the admin entered by hand.

When no candidate is right, the Match Review panel takes an issue id or URL
beside each source. They name one issue on several sources, so they are
fetched together and merged in the run's source order, and the rest of the
series is asked again. These tests run comicbox's real merge on a real
archive, with fake online sources standing in for the APIs.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, override

from codex.librarian.onlinetag.session_cache import (
    get_pending_prompts,
    set_pending_prompts,
)
from codex.librarian.onlinetag.session_snapshot import get_resolved_outcomes
from codex.librarian.onlinetag.session_state import SessionState
from codex.librarian.onlinetag.statuses import USER_MATCHED, USER_SKIPPED
from codex.librarian.onlinetag.tasks import OnlineTagPromptResponseTask
from codex.librarian.scribe.tagwrite_errors import get_tag_write_errors
from codex.models import ComicboxTaggingDefaults
from tests.onlinetag_merge_fakes import (
    COMICVINE_ID,
    METRON_ID,
    comic_entry,
    fake_sources,
    make_prompt,
    write_archive,
)
from tests.onlinetag_session_fakes import (
    FakeSession,
    OnlineTagSessionTestCase,
    double,
    make_comic,
    make_series_comics,
)

if TYPE_CHECKING:
    from codex.models import Comic

# An id the admin enters for Metron when the run already wrote another.
ENTERED_METRON_ID: Final = 202


class ManualIdsTestCase(OnlineTagSessionTestCase):
    """Comic Vine asked; the admin answers with ids of their own."""

    @override
    def setUp(self) -> None:
        super().setUp()
        ComicboxTaggingDefaults.objects.filter(pk=1).update(comicvine_key="k")

    def _prompt(
        self, comics: list[Comic], *, fingerprint: str = "fp1", **kwargs: Any
    ) -> dict[str, Any]:
        """Cache Comic Vine's prompt for ``comics``; their archives are real."""
        for comic in comics:
            write_archive(comic, "old title")
        prompt = make_prompt(
            [comic_entry(comic) for comic in comics],
            fingerprint=fingerprint,
            **kwargs,
        )
        prompts = get_pending_prompts()
        prompts[fingerprint] = prompt
        set_pending_prompts(prompts)
        return prompt

    def _answer(self, ids: dict[str, int], fingerprint: str = "fp1") -> None:
        self.manager.resolve_prompt(fingerprint, "manual", ids, None)

    def _written(self, comic: Comic) -> dict[str, Any]:
        """Return the tags the answer queued for ``comic``."""
        (write,) = [task for task in self.write_tasks() if comic.pk in task.comic_pks]
        return write.per_comic_patches[comic.pk]

    @staticmethod
    def _error() -> str:
        (error,) = get_tag_write_errors()
        return error["error"]


class ManualIdsFetchTests(ManualIdsTestCase):
    """The entered ids are fetched by id, together, in the run's order."""

    def test_ids_merge_in_the_runs_order(self) -> None:
        comic = make_comic()
        self._prompt([comic])

        with fake_sources() as sources:
            self._answer({"comicvine": COMICVINE_ID, "metron": METRON_ID})

        tags = self._written(comic)
        # Metron ranks first in the run, so its title wins the merge.
        assert tags["title"] == "title from metron"
        assert set(tags["identifiers"]) == {"metron", "comicvine"}
        assert sources["metron"].get_calls == [METRON_ID]
        assert sources["comicvine"].get_calls == [COMICVINE_ID]
        # Never searched: a hand-entered id is fetched directly.
        assert FakeSession.preloaded == []
        assert get_tag_write_errors() == []

    def test_without_a_recorded_order_the_supported_order_ranks(self) -> None:
        comic = make_comic()
        prompt = self._prompt([comic])
        del prompt["source_order"]
        set_pending_prompts({"fp1": prompt})

        with fake_sources():
            self._answer({"comicvine": COMICVINE_ID, "metron": METRON_ID})

        assert self._written(comic)["title"] == "title from metron"

    def test_a_higher_sources_stored_id_still_merges_in(self) -> None:
        """Answering for Comic Vine alone keeps what Metron wrote on top."""
        comic = make_comic()
        prompt = self._prompt([comic])
        prompt["comics"] = [comic_entry(comic, metron=METRON_ID)]
        set_pending_prompts({"fp1": prompt})

        with fake_sources() as sources:
            self._answer({"comicvine": COMICVINE_ID})

        assert self._written(comic)["title"] == "title from metron"
        assert sources["metron"].get_calls == [METRON_ID]

    def test_an_entered_id_replaces_the_stored_one(self) -> None:
        comic = make_comic()
        prompt = self._prompt([comic])
        prompt["comics"] = [comic_entry(comic, metron=METRON_ID)]
        set_pending_prompts({"fp1": prompt})

        with fake_sources() as sources:
            self._answer({"comicvine": COMICVINE_ID, "metron": ENTERED_METRON_ID})

        assert sources["metron"].get_calls == [ENTERED_METRON_ID]
        identifiers = self._written(comic)["identifiers"]
        assert identifiers["metron"]["key"] == str(ENTERED_METRON_ID)

    def test_a_first_wins_run_merges_no_stored_id(self) -> None:
        comic = make_comic()
        prompt = self._prompt([comic], merge_all_sources=False)
        prompt["comics"] = [comic_entry(comic, metron=METRON_ID)]
        set_pending_prompts({"fp1": prompt})

        with fake_sources() as sources:
            self._answer({"comicvine": COMICVINE_ID})

        assert sources["metron"].get_calls == []
        assert self._written(comic)["title"] == "title from comicvine"


class ManualIdsUnresolvedTests(ManualIdsTestCase):
    """An id that does not resolve is reported; what did is written."""

    def test_an_unresolved_primary_hands_over_to_the_next(self) -> None:
        comic = make_comic()
        self._prompt([comic])

        with fake_sources() as sources:
            sources["metron"].failing.add(METRON_ID)
            self._answer({"metron": METRON_ID, "comicvine": COMICVINE_ID})

        tags = self._written(comic)
        assert tags["title"] == "title from comicvine"
        assert "metron" not in tags["identifiers"]
        assert self._error() == f"chosen issue metron:{METRON_ID} did not resolve"

    def test_an_unresolved_extra_is_reported_and_the_rest_written(self) -> None:
        comic = make_comic()
        self._prompt([comic])

        with fake_sources() as sources:
            sources["comicvine"].failing.add(COMICVINE_ID)
            self._answer({"metron": METRON_ID, "comicvine": COMICVINE_ID})

        assert self._written(comic)["title"] == "title from metron"
        assert self._error() == (
            f"chosen issue comicvine:{COMICVINE_ID} did not resolve"
        )

    def test_nothing_resolved_writes_nothing(self) -> None:
        comic = make_comic()
        self._prompt([comic])

        with fake_sources() as sources:
            sources["metron"].failing.add(METRON_ID)
            sources["comicvine"].failing.add(COMICVINE_ID)
            self._answer({"metron": METRON_ID, "comicvine": COMICVINE_ID})

        assert not self.write_tasks()
        assert self._error() == (
            f"chosen issue metron:{METRON_ID}, comicvine:{COMICVINE_ID} did not resolve"
        )
        # The admin answered; no fresh question replaces theirs.
        assert get_pending_prompts() == {}

    def test_every_resolved_source_is_noted_on_the_comics_other_prompt(
        self,
    ) -> None:
        comic = make_comic()
        self._prompt([comic], fingerprint="fp2", source="versedb")
        self._prompt([comic])

        with fake_sources():
            self._answer({"metron": METRON_ID, "comicvine": COMICVINE_ID})

        other = get_pending_prompts()["fp2"]["comics"][0]
        assert other["tagged_ids"] == {"metron": METRON_ID, "comicvine": COMICVINE_ID}


class AnswerOutcomeTests(ManualIdsTestCase):
    """An answer records an outcome only for the comics it speaks for."""

    def test_entered_sources_match_and_the_asking_one_is_skipped(self) -> None:
        comics = make_series_comics(3)
        self._prompt(comics)

        with fake_sources():
            self._answer({"metron": METRON_ID})

        outcomes = get_resolved_outcomes()
        assert outcomes[comics[0].pk] == {
            "status": USER_MATCHED,
            "sources": {"metron": USER_MATCHED, "comicvine": USER_SKIPPED},
        }
        # The id named one issue: the rest of the series is asked again,
        # not recorded as answered.
        assert comics[1].pk not in outcomes
        assert comics[2].pk not in outcomes

    def test_an_id_for_the_asking_source_matches_it(self) -> None:
        comic = make_comic()
        self._prompt([comic])

        with fake_sources():
            self._answer({"comicvine": COMICVINE_ID})

        assert get_resolved_outcomes()[comic.pk] == {
            "status": USER_MATCHED,
            "sources": {"comicvine": USER_MATCHED},
        }

    def test_the_rest_of_the_series_is_asked_next(self) -> None:
        comics = make_series_comics(3)
        other = make_comic(name="other")
        self._prompt([other], fingerprint="fp0")
        self._prompt(comics)

        with fake_sources():
            self._answer({"comicvine": COMICVINE_ID})

        prompts = get_pending_prompts()
        assert list(prompts) == ["fp1", "fp0"]
        assert [c["pk"] for c in prompts["fp1"]["comics"]] == [
            comics[1].pk,
            comics[2].pk,
        ]
        assert [w.comic_pks for w in self.write_tasks()] == [frozenset({comics[0].pk})]

    def test_a_follower_skipped_after_a_pick_with_no_volume_reads_skipped(
        self,
    ) -> None:
        """
        A pick with no volume names one issue, like an entered id.

        Its followers are asked again, so the pick must not record them as
        matched: a later skip of theirs could not undo it, since a match
        outranks a skip.
        """
        comics = make_series_comics(2)
        self._prompt(comics)

        with fake_sources():
            self.manager.resolve_prompt("fp1", "choose", 0, None)
        assert get_pending_prompts()["fp1"]["pk"] == comics[1].pk
        self.manager.resolve_prompt("fp1", "skip", None, None)

        outcomes = get_resolved_outcomes()
        assert outcomes[comics[0].pk]["status"] == USER_MATCHED
        assert outcomes[comics[1].pk] == {
            "status": USER_SKIPPED,
            "sources": {"comicvine": USER_SKIPPED},
        }

    def test_a_re_asked_prompt_picked_with_no_volume_records_nothing(self) -> None:
        """Its candidates are another comic's issues: nothing transfers."""
        comics = make_series_comics(3)
        self._prompt(comics)

        with fake_sources():
            self.manager.resolve_prompt("fp1", "choose", 0, None)
            self.manager.resolve_prompt("fp1", "choose", 0, None)

        outcomes = get_resolved_outcomes()
        assert comics[1].pk not in outcomes
        assert comics[2].pk not in outcomes
        assert [c["pk"] for c in get_pending_prompts()["fp1"]["comics"]] == [
            comics[1].pk,
            comics[2].pk,
        ]

    def test_mid_scan_every_comic_is_answered_but_one_recorded(self) -> None:
        comics = make_series_comics(2)
        self._prompt(comics)
        state = SessionState(
            session=double(FakeSession()),
            path_to_pk={Path(c.path): c.pk for c in comics},
        )
        task = OnlineTagPromptResponseTask(
            prompt_fingerprint="fp1", action="manual", payload={"metron": METRON_ID}
        )

        self.manager._defer_prompt_response(state, task)  # noqa: SLF001

        assert state.answered_pks == {c.pk for c in comics}
        outcomes = get_resolved_outcomes()
        assert outcomes[comics[0].pk]["sources"] == {
            "metron": USER_MATCHED,
            "comicvine": USER_SKIPPED,
        }
        assert comics[1].pk not in outcomes
        # A hand-entered id transfers to no other issue mid-scan either.
        assert state.answers == []
        assert len(state.deferred_applies) == 1
