"""
The online tagger waits for a comic's tag write to land before reading it.

A scan flushes its writes to the scribe and applies the answers given mid-scan
in the same instant. While the scribe renames the archives, and repacks a CBR
as a CBZ, the rows still name the old files. So every write the online tagger
queues is announced, and every place it reads paths from the database waits
on those comics first. No scribe runs here: a patched wait stands in for the
write landing, renaming the file and moving the row in the test's own thread,
where the ``TestCase`` transaction can see it.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Final
from unittest.mock import ANY, MagicMock, patch

from loguru import logger

from codex.librarian.onlinetag.session_cache import set_pending_prompts
from codex.librarian.onlinetag.session_state import SessionState
from codex.librarian.onlinetag.tag_pass_runner import TagPassRunner
from codex.librarian.onlinetag.tasks import BulkOnlineTagTask
from codex.librarian.scribe.tagwrite_pending import wait_settled
from codex.models import Comic
from tests.onlinetag_session_fakes import (
    APPLY_FETCH_TARGET,
    PATCH_TARGET,
    FakePassRunner,
    FakeSession,
    OnlineTagSessionTestCase,
    double,
    make_comic,
)

APPLY_WAIT_TARGET: Final = "codex.librarian.onlinetag.prompt_apply.wait_settled"
SCAN_WAIT_TARGET: Final = "codex.librarian.onlinetag.session_manager.wait_settled"
_TAGS: Final = {"series": "X"}


def _as_cbr(comic: Comic) -> Path:
    """Make ``comic`` a CBR on disk and in its row, as before a conversion."""
    cbz = Path(comic.path)
    cbr = cbz.with_suffix(".cbr")
    cbz.rename(cbr)
    Comic.objects.filter(pk=comic.pk).update(path=str(cbr), file_type="CBR")
    return cbr


def _write_lands(old: Path, final: Path) -> Callable[..., bool]:
    """Stand in for the wait: the write renames the archive, then moves the row."""

    def _land(_pks, _log) -> bool:
        old.rename(final)
        Comic.objects.filter(path=str(old)).update(path=str(final))
        return True

    return _land


class ProducersAnnounceTests(OnlineTagSessionTestCase):
    """Every write the online tagger queues is counted before it is queued."""

    def _assert_announced(self) -> None:
        (task,) = self.write_tasks()
        assert task.announced
        # Queued, and the grace is zero under test: the reader goes ahead.
        log = MagicMock()
        assert not wait_settled(task.comic_pks, log)
        log.info.assert_called_once()

    def test_a_flushed_scan_batch_is_announced(self) -> None:
        runner = TagPassRunner(
            double(logger),
            double(self.queue),
            double(MagicMock()),
            lambda _state: None,
            lambda *_args, **_kwargs: None,
        )
        state = SessionState(session=double(FakeSession()))

        runner._flush_batch(state, {1: dict(_TAGS)})  # noqa: SLF001

        self._assert_announced()

    def test_a_prefetched_batch_is_announced(self) -> None:
        state = SessionState(session=double(FakeSession()))

        self.manager._commit_prefetch(  # noqa: SLF001
            state, {1: Path("c.cbz")}, {1: dict(_TAGS)}
        )

        self._assert_announced()

    def test_an_applied_answer_is_announced(self) -> None:
        applier = self.manager._prompt_applier  # noqa: SLF001

        applier._enqueue_resolved_write(  # noqa: SLF001
            {"formats": ["COMIC_INFO"]}, 1, dict(_TAGS), "c.cbz", sources=("metron",)
        )

        self._assert_announced()


class AnswerWaitsForWriteTests(OnlineTagSessionTestCase):
    """An answer applied while the comic's write is in flight reads its new path."""

    def test_the_answer_fetches_against_the_path_the_write_left(self) -> None:
        comic = make_comic(name="Foo")
        cbr = _as_cbr(comic)
        final = cbr.with_name("Foo #001 (2020).cbz")
        set_pending_prompts(
            {
                "fp1": {
                    "fingerprint": "fp1",
                    "pk": comic.pk,
                    "path": str(cbr),
                    "source": "metron",
                    "candidates": [{"issue_id": 123, "source": "metron"}],
                    "mode": "auto",
                    "formats": ["COMIC_INFO"],
                    "delete_original": True,
                    "rename": True,
                }
            }
        )
        fetched: list[Path] = []

        def _fetch(path, *_args, **_kwargs) -> dict:
            fetched.append(Path(path))
            return dict(_TAGS)

        with (
            patch(APPLY_WAIT_TARGET, side_effect=_write_lands(cbr, final)) as wait,
            patch(APPLY_FETCH_TARGET, _fetch),
        ):
            self.manager.resolve_prompt("fp1", "choose", 0, None)

        wait.assert_called_once_with((comic.pk,), ANY)
        assert fetched == [final]
        (write,) = self.write_tasks()
        assert write.comic_pks == frozenset({comic.pk})
        assert write.announced


class ScanWaitsForWriteTests(OnlineTagSessionTestCase):
    """A scan, or a scan merged into one, reads the paths a landed write left."""

    @staticmethod
    def _task(comic: Comic) -> BulkOnlineTagTask:
        return BulkOnlineTagTask(
            comic_pks=frozenset({comic.pk}), session_id="scan-1", sources=("metron",)
        )

    def test_a_scan_waits_before_reading_its_comics(self) -> None:
        comic = make_comic(name="Foo")
        old = Path(comic.path)
        final = old.with_name("Foo #001 (2020).cbz")
        searched: list[Path] = []
        self.manager._pass_runner = double(  # noqa: SLF001
            FakePassRunner(lambda _state, paths, **_kwargs: searched.extend(paths))
        )
        task = self._task(comic)

        with (
            patch(SCAN_WAIT_TARGET, side_effect=_write_lands(old, final)) as wait,
            patch(PATCH_TARGET, FakeSession),
        ):
            self.manager.run_session(task)

        wait.assert_called_once_with(task.comic_pks, ANY)
        assert searched == [final]

    def test_a_merged_scan_waits_before_reading_its_comics(self) -> None:
        held = make_comic(name="held")
        comic = make_comic(name="Foo", issue_number=2)
        old = Path(comic.path)
        final = old.with_name("Foo #002 (2020).cbz")
        state = SessionState(
            session=double(FakeSession()),
            path_to_pk={Path(held.path): held.pk},
            total_comics=1,
        )
        task = self._task(comic)

        with patch(SCAN_WAIT_TARGET, side_effect=_write_lands(old, final)) as wait:
            self.manager._merge_task(state, task)  # noqa: SLF001

        wait.assert_called_once_with(task.comic_pks, ANY)
        assert state.pending_paths == [final]
        assert state.path_to_pk[final] == comic.pk
