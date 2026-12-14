"""
Apply an admin's answer to a deferred online-tagging match prompt.

Answering is fully decoupled from the scan that raised the question: the
deferred-prompt fingerprint is deterministic across processes, so this builds
a *fresh* comicbox session and replays the pick into it. A scan may still be
running, may have finished hours ago, or may have been a different daemon
entirely.

One prompt is one *question*, not one comic. Comicbox fingerprints a prompt at
series level so a single pick answers a whole run, which means an answer here
usually has several comics to write:

- The **representative** — the comic whose candidates were scored and rendered
  in the review dialog — is pinned straight to the chosen candidate's issue id
  and fetched by it, never re-searched.
- Its **followers**, the other issues of that series, share the *volume* and
  not the issue. Each replays its own lookup with the pick preloaded, so
  comicbox re-maps it onto whichever of that comic's candidates carries the
  chosen volume.
- When the pick names no volume there is nothing to transfer, so the followers
  go back in the queue for an answer of their own rather than being written
  from another issue's match. An issue id the admin entered by hand, when no
  candidate was right, names one issue the same way.

An entered answer may carry an id for each of several sources. They are the
same issue, so they are fetched together and merged in the run's order.

In a Merge all sources run the pick is one source's answer among several,
and comicbox lets the first source in the run's order win every single-valued
tag they disagree on. Written alone, a lower-priority pick would overwrite
what a higher-priority source already gave the comic, so each comic's
higher-priority issue ids are fetched again with the pick and comicbox merges
them in that order (see ``_higher_priority_ids``). Two prompts on one comic
answered in a row find each other the same way: once a pick's write is
queued, its issue id is noted on that comic in every other pending prompt,
since the database has it only after the write is re-imported.

Split out of :mod:`~codex.librarian.onlinetag.session_manager`, which owns the
scan; this owns what happens after one.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

from comicbox.exceptions import ComicboxError
from comicbox.online_session import MatchMode, OnlineSession

from codex.librarian.notifier.tasks import (
    ONLINE_TAG_PROMPT_TASK,
    TAG_WRITE_ERRORS_CHANGED_TASK,
)
from codex.librarian.onlinetag.explicit_id import (
    fetch_tags_by_explicit_id,
    fetched_issue_id,
    resolved_id_sources,
)
from codex.librarian.onlinetag.session_cache import (
    add_pending_prompts,
    note_written_ids,
    prompt_comics,
)
from codex.librarian.onlinetag.session_snapshot import record_resolution
from codex.librarian.onlinetag.session_state import CLIENT_NAME, serialize_prompt
from codex.librarian.onlinetag.sources import SUPPORTED_SOURCES, configured_sources
from codex.librarian.onlinetag.statuses import USER_MATCHED, USER_SKIPPED
from codex.librarian.onlinetag.stored_id_prepass import build_stored_id_map
from codex.librarian.scribe.tagwrite_errors import add_tag_write_error
from codex.librarian.scribe.tagwrite_pending import queue_tag_write, wait_settled
from codex.librarian.scribe.tasks import BulkTagWriteTask
from codex.models.comic import Comic
from codex.settings import COMICBOX_ONLINE_CONFIG

if TYPE_CHECKING:
    from collections.abc import Callable
    from multiprocessing import Queue
    from typing import Literal

    from comicbox.online_session import OnlineCredentials
    from loguru._logger import Logger

#: (action, payload, chosen_volume_id) — the admin's answer as the review
#: dialog sends it, carried together because every step needs all three.
type Resolution = tuple[str, Any, int | None]
#: pk -> {source: issue id}: the ids an answer's queued writes carry.
type WrittenIds = dict[int, dict[str, int]]
#: Marks a prompt re-asked for a series' remaining comics: its candidates are
#: the issues of the comic first asked about, so only their volume transfers.
REQUEUED_KEY: Final = "requeued"


def comic_prompt(prompt: dict[str, Any], comic: dict[str, Any]) -> dict[str, Any]:
    """
    Narrow a series-level prompt to one of the comics it answers for.

    The apply path works one comic at a time, and the steps it hands the
    prompt to read ``pk`` / ``path`` off it — a re-queue after a drifted
    replay most of all, which must name the comic that drifted rather than the
    series' representative.
    """
    return {
        **prompt,
        "pk": comic["pk"],
        "path": comic.get("path") or "",
        "comics": [dict(comic)],
    }


def answered_comics(
    prompt: Mapping[str, Any], action: str, chosen_volume_id: int | None
) -> tuple[dict[str, Any], ...]:
    """
    Return the comics an answer speaks for: the ones it writes or skips.

    A skip, or a pick that names a volume, speaks for every comic waiting on
    the question. A pick with no volume, or a hand-entered id, names one
    issue: it answers the representative and the rest of the series is
    asked again (see ``PromptApplier._apply_to_comics``). On a prompt that
    was itself re-asked, a pick with no volume answers none of them.
    """
    comics = prompt_comics(prompt)
    if action == "skip" or (action == "choose" and chosen_volume_id is not None):
        return comics
    if action == "choose" and prompt.get(REQUEUED_KEY):
        return ()
    return comics[:1]


def answer_statuses(
    prompt: Mapping[str, Any], action: str, payload: Any
) -> dict[str, str]:
    """
    Return the outcome an answer records for each source it speaks for.

    Ids entered by hand match their sources, and the source that asked,
    given none of its own, is skipped. Otherwise the answer is the asking
    source's alone.
    """
    source = str(prompt.get("source") or "")
    if action == "skip":
        return {source: USER_SKIPPED}
    if action == "manual" and isinstance(payload, Mapping):
        statuses = dict.fromkeys(map(str, payload), USER_MATCHED)
        if source:
            statuses.setdefault(source, USER_SKIPPED)
        return statuses
    return {source: USER_MATCHED}


def record_answer(
    prompt: Mapping[str, Any], action: str, payload: Any, chosen_volume_id: int | None
) -> None:
    """Record an answer's outcome for every comic and source it speaks for."""
    statuses = answer_statuses(prompt, action, payload)
    for comic in answered_comics(prompt, action, chosen_volume_id):
        for source, status in statuses.items():
            record_resolution(comic["pk"], status, source or None)


def _run_order(prompt: Mapping[str, Any]) -> tuple[str, ...]:
    """Name the run's sources in priority order, then any it left out."""
    order = tuple(str(name) for name in prompt.get("source_order") or ())
    return (*order, *(name for name in SUPPORTED_SOURCES if name not in order))


def _in_run_order(prompt: Mapping[str, Any], ids: Mapping[str, int]) -> dict[str, int]:
    """Sort an answer's ids by the run's source order."""
    ranked = _run_order(prompt)

    def rank(item: tuple[str, int]) -> int:
        return ranked.index(item[0]) if item[0] in ranked else len(ranked)

    return dict(sorted(ids.items(), key=rank))


def _named(ids: Mapping[str, int]) -> str:
    """Name ids as the error panel shows them: ``metron:1, comicvine:2``."""
    return ", ".join(f"{source}:{issue_id}" for source, issue_id in ids.items())


class PromptApplier:
    """Write an answered match prompt to every comic it speaks for."""

    def __init__(
        self,
        log: Logger,
        librarian_queue: Queue,
        build_credentials: Callable[[], OnlineCredentials | None],
    ) -> None:
        """Wire the applier to its log, queue, and credential source."""
        self.log = log
        self.librarian_queue = librarian_queue
        self._build_credentials = build_credentials
        self._written: WrittenIds = {}

    def apply(
        self,
        prompt: dict[str, Any],
        action: str,
        payload: Any,
        chosen_volume_id: int | None,
    ) -> WrittenIds:
        """
        Apply the admin's pick to every comic this one question answers for.

        Returns the issue id each comic's write was queued with. Every
        pending prompt is noted with them already; a caller holding answers
        it has taken out of the cache notes them on those itself.
        """
        self._written = {}
        self._apply_to_comics(prompt, action, payload, chosen_volume_id)
        return self._written

    def _apply_to_comics(
        self,
        prompt: dict[str, Any],
        action: str,
        payload: Any,
        chosen_volume_id: int | None,
    ) -> None:
        """Write the pick to the representative, then to its followers."""
        comics = prompt_comics(prompt)
        source = prompt.get("source") or ""
        if not comics or not source:
            self.log.warning("Online tag: prompt missing comic reference; skipping.")
            return
        credentials = self._build_credentials()
        if not credentials:
            self.log.warning("Online tag: no credentials for prompt resolution.")
            return
        resolution = (action, payload, chosen_volume_id)
        if prompt.get(REQUEUED_KEY) and action == "choose":
            self._apply_volume_to_all(prompt, list(comics), resolution, credentials)
            return
        representative, *followers = comics
        self._apply_to_representative(prompt, representative, resolution, credentials)
        if not followers:
            return
        if action == "choose" and chosen_volume_id is not None:
            self._apply_to_followers(prompt, followers, resolution, credentials)
        else:
            self._requeue_untransferable(prompt, followers)

    def _apply_to_representative(
        self,
        prompt: dict[str, Any],
        comic: dict[str, Any],
        resolution: Resolution,
        credentials: OnlineCredentials,
    ) -> None:
        """Apply the pick to the comic whose candidates the admin looked at."""
        action, payload, chosen_volume_id = resolution
        pk = comic["pk"]
        path_str = self._refresh_comic_path(pk, comic.get("path") or "")
        if not path_str:
            return
        source = prompt.get("source") or ""
        scoped = comic_prompt(prompt, comic)
        action, payload = self._explicit_resolution(prompt, action, payload)
        # A concrete pick (a candidate with a known issue id) is fetched
        # directly by id — never re-searched. A re-search replay drifts under
        # rate limiting (a different candidate set misses the preloaded
        # fingerprint), which would silently discard the admin's choice and
        # re-queue a fresh, often worse, prompt. Direct id fetch is immune.
        # Ids the admin entered by hand are fetched the same way.
        if ids := self._explicit_ids(action, payload, source):
            self._apply_explicit_ids(scoped, pk, ids, path_str, credentials)
        else:
            replay = (action, payload, chosen_volume_id)
            self._apply_replayed_search(scoped, pk, path_str, credentials, replay)

    def _apply_to_followers(
        self,
        prompt: dict[str, Any],
        followers: list[dict[str, Any]],
        resolution: Resolution,
        credentials: OnlineCredentials,
    ) -> None:
        """
        Apply the picked volume to the rest of the series, one lookup each.

        Deliberately NOT the representative's issue id: these are different
        issues of the same series, so what transfers is the volume. Each comic
        replays its own search with the pick preloaded, and comicbox re-maps it
        onto whichever candidate carries that volume. One that no longer finds
        it re-queues a prompt of its own rather than taking a wrong issue.
        """
        count = len(followers)
        self.log.info(
            f"Online tag: applying the pick to {count} more comics of the series."
        )
        for comic in followers:
            pk = comic["pk"]
            path_str = self._refresh_comic_path(pk, comic.get("path") or "")
            if not path_str:
                continue
            self._apply_replayed_search(
                comic_prompt(prompt, comic), pk, path_str, credentials, resolution
            )

    def _apply_volume_to_all(
        self,
        prompt: dict[str, Any],
        comics: list[dict[str, Any]],
        resolution: Resolution,
        credentials: OnlineCredentials,
    ) -> None:
        """
        Answer a re-queued prompt: only a chosen volume speaks for its comics.

        Its candidates are the issues of the comic first asked about, none of
        them an issue of these, so a choice pins no issue id. Each comic, the
        first included, replays its own search with the volume. A choice with
        no volume speaks for none of them, so they are asked again.
        """
        if resolution[2] is None:
            self._requeue_untransferable(prompt, comics)
            return
        self._apply_to_followers(prompt, comics, resolution, credentials)

    def _requeue_untransferable(
        self, prompt: dict[str, Any], followers: list[dict[str, Any]]
    ) -> None:
        """
        Re-ask for the comics an untransferable pick cannot speak for.

        A pick with no volume id behind it, or a hand-entered issue id, names
        one issue. The other issues of the series were waiting on the same
        question, so they go back in the queue under it — answering again
        peels off one comic at a time rather than writing one issue's match
        onto all of them. The candidates stay, marked as another comic's:
        choosing one transfers its volume, never its issue id.
        """
        remaining = {
            **comic_prompt(prompt, followers[0]),
            "comics": list(followers),
            REQUEUED_KEY: True,
        }
        # Asked next: the admin is answering this series now.
        add_pending_prompts({prompt["fingerprint"]: remaining}, first=True)
        self.librarian_queue.put(ONLINE_TAG_PROMPT_TASK)
        count = len(followers)
        self.log.info(
            f"Online tag: the answer named one issue; re-queued {count} more comics."
        )

    # --- one comic ------------------------------------------------------

    @staticmethod
    def _explicit_resolution(
        prompt: dict[str, Any], action: str, payload: Any
    ) -> tuple[str, Any]:
        """
        Pin a chosen candidate to its issue id.

        A fresh search may return candidates in a different order, so a bare
        ``choose`` index could select the wrong issue. Re-map the index to the
        candidate's stable ``issue_id`` and apply it as a ``manual`` pick,
        which fetches that exact issue regardless of search ordering.
        """
        if action != "choose":
            return action, payload
        candidates = prompt.get("candidates") or []
        index = payload if isinstance(payload, int) else None
        if index is None or not (0 <= index < len(candidates)):
            return action, payload
        chosen = candidates[index]
        issue_id = chosen.get("issue_id")
        source = chosen.get("source") or prompt.get("source")
        if issue_id and source:
            return "manual", f"{source}:{issue_id}"
        return action, payload

    @staticmethod
    def _explicit_ids(action: str, payload: Any, default_source: str) -> dict[str, int]:
        """
        Return the issue ids a ``manual`` answer names, by source.

        A mapping is the ids the admin entered beside their sources. A
        ``source:issue_id`` string, a pinned pick or an answer sent the
        older way, names one. Anything else names none and is replayed.
        """
        if action != "manual":
            return {}
        if isinstance(payload, Mapping):
            return {
                str(source): issue_id
                for source, issue_id in payload.items()
                if isinstance(issue_id, int)
            }
        if not isinstance(payload, str):
            return {}
        src, sep, id_str = payload.partition(":")
        if not sep:
            return {}
        try:
            issue_id = int(id_str)
        except (TypeError, ValueError):
            return {}
        return {src or default_source: issue_id}

    @staticmethod
    def _sources_above(
        prompt: dict[str, Any], source: str, credentials: OnlineCredentials
    ) -> tuple[str, ...]:
        """
        Name the run's sources ranked above ``source``, in priority order.

        Empty, so the pick applies on its own, for a first-wins run, a
        prompt cached before the run's order was recorded, and the run's
        top source. A source the run left out, which an id entered by hand
        can name, ranks below all of the run's. A source that has lost its
        credentials since is left out.
        """
        order = tuple(str(name) for name in prompt.get("source_order") or ())
        ranked = _run_order(prompt)
        if not prompt.get("merge_all_sources") or not order or source not in ranked:
            return ()
        configured = configured_sources(credentials)
        return tuple(
            name
            for name in ranked[: ranked.index(source)]
            if name in order and name in configured
        )

    @staticmethod
    def _tagged_ids(prompt: dict[str, Any], pk: int) -> dict[str, Any]:
        """Return the issue ids the scan saw other sources write this comic with."""
        comic = next((c for c in prompt_comics(prompt) if c["pk"] == pk), {})
        return comic.get("tagged_ids") or {}

    @classmethod
    def _higher_priority_ids(
        cls,
        prompt: dict[str, Any],
        pk: int,
        source: str,
        credentials: OnlineCredentials,
    ) -> dict[str, int]:
        """
        Name the issue ids the sources ranked above ``source`` gave this comic.

        comicbox merges only the sources one lookup fetched, so the apply
        fetches these again by id with the pick, in the run's order. An id
        comes from the database, where the re-import after a write leaves
        it, else from what the scan saw that source write (the comic's
        ``tagged_ids``): the scan writes only once it ends, so an answer
        given before that write is re-imported finds nothing in the
        database. A source with neither is left out, never searched.
        """
        higher = cls._sources_above(prompt, source, credentials)
        if not higher:
            return {}
        stored = build_stored_id_map((pk,), higher).get(pk, {})
        scanned = cls._tagged_ids(prompt, pk)
        found = {name: stored.get(name) or scanned.get(name) for name in higher}
        return {name: id_ for name, id_ in found.items() if isinstance(id_, int)}

    @classmethod
    def _merge_ids(
        cls,
        prompt: dict[str, Any],
        pk: int,
        entered: Mapping[str, int],
        credentials: OnlineCredentials,
    ) -> dict[str, int]:
        """
        Name the stored ids merged in with the ones an answer names.

        In a merge run the sources ranked above the lowest one answered
        keep their say, as they do over a pick, except where the answer
        gives an id of its own.
        """
        *_, lowest = entered
        higher = cls._higher_priority_ids(prompt, pk, lowest, credentials)
        return {name: id_ for name, id_ in higher.items() if name not in entered}

    @staticmethod
    def _fetch_in_run_order(
        prompt: Mapping[str, Any],
        primary: tuple[str, int],
        extras: Mapping[str, int],
        path_str: str,
        credentials: OnlineCredentials,
    ) -> dict[str, Any] | None:
        """Fetch the primary issue by id, merged with the others in run order."""
        src, issue_id = primary
        return fetch_tags_by_explicit_id(
            Path(path_str),
            src,
            issue_id,
            credentials,
            extra_ids=tuple(extras.items()),
            order=_run_order(prompt),
        )

    def _report_apply_failure(self, path_str: str, msg: str) -> None:
        """Log + surface a failed prompt apply in the admin Tagging error panel."""
        self.log.warning(f"Online tag: {msg} ({path_str})")
        add_tag_write_error(path_str, msg)
        self.librarian_queue.put(TAG_WRITE_ERRORS_CHANGED_TASK)

    def _refresh_comic_path(self, pk: int, prompt_path: str) -> str:
        """
        Return the comic's current path, preferring the DB row over the prompt.

        A prompt's serialized path goes stale between deferral and answer —
        most commonly when an earlier write for the same comic ran with
        rename enabled and moved the file. The DB row follows the rename, but
        only once that write has landed: while it runs, the archive is
        renamed (or repacked from CBR to CBZ) before its row moves. So this
        waits out the comic's queued or running write first, and then the
        row is the fresher reference. A missing row means the comic was
        deleted (or re-imported under a new pk after a rename the DB never
        synced); surface that instead of fetching against a dead path.
        """
        wait_settled((pk,), self.log)
        comic = Comic.objects.filter(pk=pk).only("path").first()
        if comic:
            return comic.path
        self._report_apply_failure(
            prompt_path, "comic no longer in the database; answer not applied"
        )
        return ""

    def _fetch_entered(
        self,
        prompt: dict[str, Any],
        entered: Mapping[str, int],
        merged: Mapping[str, int],
        path_str: str,
        credentials: OnlineCredentials,
    ) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
        """
        Fetch the answer's ids, each in turn the primary until one resolves.

        comicbox decides whether a fetch by id resolved on its primary
        source alone, so one that does not hands that role to the next.
        Returns the tags and the answer's sources whose ids came back in
        them.
        """
        remaining = dict(entered)
        while remaining:
            primary, *rest = remaining.items()
            others = dict(rest)
            tags = self._fetch_in_run_order(
                prompt, primary, {**others, **merged}, path_str, credentials
            )
            if tags:
                return tags, (primary[0], *resolved_id_sources(tags, others))
            remaining = others
        return None, ()

    def _apply_explicit_ids(
        self,
        prompt: dict[str, Any],
        pk: int,
        ids: Mapping[str, int],
        path_str: str,
        credentials: OnlineCredentials,
    ) -> None:
        """Fetch the chosen issue by id and enqueue its write (no re-search)."""
        entered = _in_run_order(prompt, ids)
        merged = self._merge_ids(prompt, pk, entered, credentials)
        try:
            tags, resolved = self._fetch_entered(
                prompt, entered, merged, path_str, credentials
            )
        except (ComicboxError, OSError) as exc:
            # The prompt is already consumed, so a swallowed failure would
            # silently discard the admin's pick — put it on the error panel.
            self._report_apply_failure(
                path_str, f"fetching chosen issue {_named(entered)} failed: {exc}"
            )
            return
        if unresolved := {s: i for s, i in entered.items() if s not in resolved}:
            # A wrong or unknown id. Don't re-queue a fresh ambiguous
            # prompt — the admin made an explicit choice. What did resolve
            # is still written.
            self._report_apply_failure(
                path_str, f"chosen issue {_named(unresolved)} did not resolve"
            )
        if tags:
            self._enqueue_resolved_write(prompt, pk, tags, path_str, sources=resolved)

    def _apply_replayed_search(
        self,
        prompt: dict[str, Any],
        pk: int,
        path_str: str,
        credentials: OnlineCredentials,
        resolution: Resolution,
    ) -> None:
        """
        Re-search and apply a pick that carries no explicit issue id.

        The ``OnlineSession`` this builds keeps a pooled Metron
        connection. Closing it here would not be enough — the
        explicit-id path builds its own — so the caller releases them
        process-wide once the task is done.
        """
        action, payload, chosen_volume_id = resolution
        source = prompt.get("source") or ""
        # defer_prompts on: the bridged selector consults the preloaded
        # resolution; without it (or a handler) an ambiguous re-search would
        # fall through to comicbox's interactive CLI prompt inside the daemon.
        session = OnlineSession(
            sources=(source,),
            credentials=credentials,
            # The persisted prompt's own "mode" key predates comicbox 5's
            # rename and is codex's cache format, versioned by
            # PROMPT_VERSION; only the comicbox kwarg moved.
            match=MatchMode(prompt.get("mode") or "auto"),
            # As the run searched: under rematch a stored issue id would
            # otherwise answer before the search the pick is preloaded for.
            rematch=bool(prompt.get("rematch")),
            defer_prompts=True,
            # The same settings the search ran with, so the replay reads
            # the response cache that search filled under /config rather
            # than comicbox's own default cache dir.
            config=COMICBOX_ONLINE_CONFIG,
            client_name=CLIENT_NAME,
        )
        session.preload_resolution(
            prompt["fingerprint"],
            action=cast("Literal['choose', 'skip', 'manual']", action),
            payload=payload,
            chosen_volume_id=chosen_volume_id,
            # A manual id names one issue, so comicbox answers only the
            # file it is given for: the path the replay tags below.
            path=Path(path_str) if action == "manual" else None,
        )
        try:
            tags = self._first_tags(session, Path(path_str))
        except (ComicboxError, OSError) as exc:
            self._report_apply_failure(
                path_str, f"re-applying chosen match failed: {exc}"
            )
            return
        if not tags:
            self._handle_unresolved(prompt, path_str, session)
            return
        tags = self._merge_in_run_order(prompt, pk, path_str, credentials, tags)
        self._enqueue_resolved_write(prompt, pk, tags, path_str, sources=(source,))

    def _merge_in_run_order(
        self,
        prompt: dict[str, Any],
        pk: int,
        path_str: str,
        credentials: OnlineCredentials,
        tags: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Merge a replayed pick under the sources ranked above it.

        The replay runs the pick's source alone because only that shows the
        pick landed: comicbox reports a match per comic, not per source, so
        a replay with the higher-priority ids pinned would read as matched
        when the pick drifted or found nothing — and a Metron answer carries
        a Comic Vine id of its own. Once it has landed, the issue it landed
        on is fetched again by id with those ids, which comicbox's response
        cache usually answers. Should that fail, the pick is written as the
        replay found it, as it was before the run's order counted.
        """
        source = prompt.get("source") or ""
        higher = self._higher_priority_ids(prompt, pk, source, credentials)
        if not higher or (issue_id := fetched_issue_id(tags, source)) is None:
            return tags
        try:
            merged = self._fetch_in_run_order(
                prompt, (source, issue_id), higher, path_str, credentials
            )
        except (ComicboxError, OSError) as exc:
            msg = f"merging in the run's source order failed: {exc}"
            self.log.warning(f"Online tag: {msg}; writing the pick alone ({path_str})")
            return tags
        return merged or tags

    def _handle_unresolved(
        self, prompt: dict[str, Any], path_str: str, session: OnlineSession
    ) -> None:
        """Log the dead resolution, re-queueing a fresh prompt if it drifted."""
        if self._repersist_drifted_prompt(prompt, session):
            self.log.warning(
                f"Online tag: prompt for {path_str} drifted; queued a fresh one."
            )
        else:
            self.log.warning(f"Online tag: no tags resolved for {path_str}.")

    def _enqueue_resolved_write(
        self,
        prompt: dict[str, Any],
        pk: int,
        tags: dict[str, Any],
        path_str: str,
        *,
        sources: tuple[str, ...],
    ) -> None:
        """Queue the write for the resolved match of ``sources`` on one comic."""
        write_task = BulkTagWriteTask(
            comic_pks=frozenset({pk}),
            per_comic_patches={pk: tags},
            mode="update",
            formats=tuple(prompt.get("formats") or ("COMIC_INFO",)),
            delete_original=bool(prompt.get("delete_original")),
            rename=bool(prompt.get("rename")),
        )
        queue_tag_write(self.librarian_queue, write_task)
        self.log.info(f"Online tag: applied resolved match for {path_str}.")
        self._note_written(pk, sources, tags)

    def _note_written(
        self, pk: int, sources: tuple[str, ...], tags: Mapping[str, Any]
    ) -> None:
        """
        Note the queued write's issue ids on the comic's other pending prompts.

        Each id is the one the written tags carry for its source, so a
        replay is noted with the issue it landed on. A source the tags carry
        no id for is not noted.
        """
        ids = {
            source: issue_id
            for source in sources
            if (issue_id := fetched_issue_id(tags, source)) is not None
        }
        if not ids:
            return
        self._written.setdefault(pk, {}).update(ids)
        if note_written_ids({pk: ids}):
            # The review dialog's copy of those prompts is now stale.
            self.librarian_queue.put(ONLINE_TAG_PROMPT_TASK)

    def _repersist_drifted_prompt(
        self, prompt: dict[str, Any], session: OnlineSession
    ) -> bool:
        """
        Re-queue the prompt when the replayed search no longer matches it.

        The deferred-prompt fingerprint embeds the candidate-id set, so a
        re-search returning a different candidate list (source data changed,
        a rate-limited series dropped out) misses the preloaded resolution
        and defers a fresh prompt instead. Persist that fresh prompt — same
        comic, new fingerprint and candidates — so the admin can answer
        again instead of the click dying silently.
        """
        pk = prompt.get("pk")
        if pk is None:
            return False
        # The comic's own entry, so what the scan noted on it (``tagged_by``)
        # survives the re-ask.
        comic = next((c for c in prompt_comics(prompt) if c["pk"] == pk), {"pk": pk})
        formats = tuple(prompt.get("formats") or ("COMIC_INFO",))
        delete_original = bool(prompt.get("delete_original"))
        rename = bool(prompt.get("rename"))
        new = {
            dp.fingerprint: serialize_prompt(
                dp,
                [{**comic, "path": str(dp.path) if dp.path else ""}],
                formats,
                delete_original=delete_original,
                rename=rename,
                source_order=tuple(prompt.get("source_order") or ()),
                merge_all_sources=bool(prompt.get("merge_all_sources")),
                rematch=bool(prompt.get("rematch")),
            )
            for dp in session.deferred_prompts()
        }
        if not new:
            return False
        add_pending_prompts(new)
        self.librarian_queue.put(ONLINE_TAG_PROMPT_TASK)
        return True

    @staticmethod
    def _first_tags(session: OnlineSession, path: Path) -> dict[str, Any] | None:
        """Return the tags from the single re-tagged comic, or None."""
        for result in session.tag_many([path]):
            # Unmatched results still carry the comic's merged existing
            # metadata; writing that would re-write the file with no new
            # information.
            if result.matched and result.tags and not result.error:
                return result.tags
            break
        return None
