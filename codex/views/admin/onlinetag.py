"""Admin Online Tagging Views."""

import contextlib
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import fields
from datetime import datetime
from types import MappingProxyType
from typing import Any, Final

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.status import HTTP_202_ACCEPTED, HTTP_409_CONFLICT

from codex.librarian.covers.path import CoverPathMixin
from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.onlinetag.session_cache import (
    get_active_scan_id,
    get_pending_prompts,
    prompt_comics,
)
from codex.librarian.onlinetag.session_snapshot import (
    get_resolved_outcomes,
    get_resume_state,
    get_snapshot,
    overlay_resolutions,
)
from codex.librarian.onlinetag.sources import SUPPORTED_SOURCES, configured_sources
from codex.librarian.onlinetag.tasks import (
    BulkOnlineTagTask,
    OnlineTagAbortTask,
    OnlineTagDismissTask,
    OnlineTagPromptResponseTask,
    OnlineTagSkipAllPromptsTask,
)
from codex.models import Comic
from codex.models.admin import ComicboxTaggingDefaults
from codex.serializers.admin.tagging import (
    OnlineTagPromptResponseSerializer,
    OnlineTagStartSerializer,
)
from codex.serializers.admin.tagging_responses import (
    FileCoverStatus,
    OnlineTagActiveSerializer,
    OnlineTagPromptsSerializer,
    OnlineTagResumedSerializer,
    OnlineTagSnapshotResponseSerializer,
    OnlineTagStartedSerializer,
)
from codex.serializers.detail import DetailSerializer
from codex.views.admin.auth import AdminAPIView
from codex.views.admin.identifier_parse import parse_identifier_input
from codex.views.admin.tagwrite import FilteredComicPksView

# Boolean scan knobs the request may omit, mapped to the field on the stored
# tagging defaults that supplies the fallback.
_FLAG_DEFAULT_FIELDS: Final = MappingProxyType(
    {
        "delete_original": "delete_original",
        "merge_all_sources": "merge_all_sources",
        "rename": "rename_files",
    }
)


class AdminOnlineTagActiveView(AdminAPIView):
    """Return the in-flight online tagging scan id, if any."""

    @extend_schema(responses=OnlineTagActiveSerializer)
    def get(self, _request):
        """Return the active scan id from the cache."""
        sid = get_active_scan_id() or None
        return Response({"session_id": sid})


def _review_sources_by_pk() -> dict[int, tuple[str, ...]]:
    """
    Map each comic still awaiting review to the source(s) that prompted.

    Walks every comic a prompt speaks for. Comicbox asks one series-level
    question for a whole series, so reading only the representative left the
    other issues marked "no match" while the batch tally still counted them
    as needing review — a row with no Review button to press.
    """
    by_pk: dict[int, list[str]] = {}
    for prompt in get_pending_prompts().values():
        source = prompt.get("source")
        for comic in prompt_comics(prompt):
            sources = by_pk.setdefault(comic["pk"], [])
            if source and source not in sources:
                sources.append(source)
    return {pk: tuple(sources) for pk, sources in by_pk.items()}


class AdminOnlineTagSnapshotView(AdminAPIView):
    """Return the live (or last-finished) online tagging session snapshot."""

    @extend_schema(responses=OnlineTagSnapshotResponseSerializer)
    def get(self, _request):
        """Return the session snapshot, reconciled with current resolutions."""
        snapshot = get_snapshot()
        if snapshot:
            snapshot = overlay_resolutions(
                snapshot, _review_sources_by_pk(), get_resolved_outcomes()
            )
            # A snapshot whose scan is no longer the active one cannot be
            # live, whatever it says. A hard-killed librarian leaves its last
            # snapshot frozen mid-lookup, and nothing repairs that until the
            # daemon next starts or the nightly janitor sweeps — until then
            # the table would keep claiming a comic is being looked up.
            if snapshot.get("active") and snapshot.get("session_id") != (
                get_active_scan_id() or ""
            ):
                snapshot["active"] = False
            # The frozen snapshot's own flag only reports that comics were
            # left unprocessed; Resume needs the descriptor that says which
            # ones and how. They can diverge (a daemon killed mid-scan), and
            # offering a button that 400s is worse than not offering it.
            resume = get_resume_state()
            snapshot["resumable"] = bool(resume and resume.get("remaining_pks"))
        return Response({"snapshot": snapshot})


def _unkeyed_detail(sources: Sequence[str], configured: frozenset[str]) -> str:
    """Say which sources a scan names that have no key, or nothing."""
    if unkeyed := [source for source in sources if source not in configured]:
        return f"No {', '.join(unkeyed)} credentials configured."
    return ""


def _default_sources(
    defaults: ComicboxTaggingDefaults | None, configured: frozenset[str]
) -> list[str]:
    """Return the sources a scan naming none runs: keyed ones, admin order first."""
    order = list((defaults.default_sources if defaults else None) or SUPPORTED_SOURCES)
    order += [source for source in SUPPORTED_SOURCES if source not in order]
    return [source for source in order if source in configured]


def _entered_ids(raw_ids: Mapping[str, str]) -> dict[str, str]:
    """Keep the sources whose id field holds more than whitespace."""
    return {source: raw for source, raw in raw_ids.items() if (raw or "").strip()}


def _parse_source_ids(
    entered: Mapping[str, str], configured: frozenset[str]
) -> dict[str, int]:
    """
    Parse ids entered beside their sources into ``{source: issue_id}``.

    Each id is read with the source it was entered for, so a bare number is
    that source's. Raises ``ValueError`` with a user-facing message for a
    source with no key or an id that names another source.
    """
    ids: dict[str, int] = {}
    for source, raw in entered.items():
        if source not in configured:
            msg = f"No {source} credentials configured."
            raise ValueError(msg)
        parsed_source, issue_id = parse_identifier_input(
            raw, source_hint=source, configured_sources=configured
        )
        if parsed_source != source:
            msg = f"That id is a {parsed_source} id, but it was entered for {source}."
            raise ValueError(msg)
        ids[source] = issue_id
    return ids


class AdminOnlineTagStartView(FilteredComicPksView):
    """Start an online tagging scan."""

    @staticmethod
    def _parse_pinned_ids(
        raw_ids: dict, sources: list, configured: frozenset[str]
    ) -> dict[str, int]:
        """
        Parse the entered per-source identifiers into ``{source: issue_id}``.

        A pinned source is fetched by that issue id instead of searched, so a
        session can mix id retrieval and search. Raises ``ValueError`` with a
        user-facing message.
        """
        entered = _entered_ids(raw_ids)
        if not entered:
            return {}
        if not configured:
            msg = "No online source credentials configured."
            raise ValueError(msg)
        if unselected := sorted(set(entered) - set(sources)):
            msg = f"Pinned id for unselected source(s): {', '.join(unselected)}."
            raise ValueError(msg)
        return _parse_source_ids(entered, configured)

    def _comic_pks_error(self, comic_pks: frozenset[int], *, pinned: bool) -> str:
        """Return a user-facing message when the resolved comics are unusable."""
        if not comic_pks:
            if pinned and self.skipped_read_only:
                return "Comic is in a read-only library."
            return "No comics matched."
        # comicbox pins an id per source for one comic; a multi-comic selection
        # has no meaningful single issue to pin.
        if pinned and len(comic_pks) > 1:
            return "Tagging by id requires a single comic."
        return ""

    @staticmethod
    def _resolve_flags(data: dict, defaults: ComicboxTaggingDefaults | None) -> dict:
        """Take each boolean knob from the request, falling back to the defaults."""
        return {
            key: bool(requested)
            if (requested := data.get(key)) is not None
            else bool(defaults and getattr(defaults, default_field))
            for key, default_field in _FLAG_DEFAULT_FIELDS.items()
        }

    @staticmethod
    def _resolve_effort(data: dict, defaults: ComicboxTaggingDefaults | None) -> str:
        """
        Take the run's effort from the request, falling back to the default.

        An empty effort is the launcher's Auto, a choice; only an omitted one
        falls back.
        """
        if (requested := data.get("effort")) is not None:
            return str(requested)
        if defaults and defaults.default_effort:
            return str(defaults.default_effort)
        return ComicboxTaggingDefaults.EffortChoices.AUTO.value

    @extend_schema(
        request=OnlineTagStartSerializer, responses={202: OnlineTagStartedSerializer}
    )
    def post(self, request):
        """Validate and enqueue a BulkOnlineTagTask."""
        serializer = OnlineTagStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            defaults = ComicboxTaggingDefaults.objects.get(pk=1)
        except ComicboxTaggingDefaults.DoesNotExist:
            defaults = None

        # Refused here, not after the 202: the daemon cannot run a source
        # with no key, and the admin would wait on a scan that never starts.
        configured = frozenset(configured_sources(defaults))
        sources = (
            data["sources"]
            if "sources" in data
            else _default_sources(defaults, configured)
        )
        if not sources:
            return Response(
                {"detail": "No online source credentials configured."}, status=400
            )
        if detail := _unkeyed_detail(sources, configured):
            return Response({"detail": detail}, status=400)

        try:
            ids = self._parse_pinned_ids(data.get("ids") or {}, sources, configured)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        comic_pks = self.resolve_comic_pks(data["collection"], data["pks"])
        if detail := self._comic_pks_error(comic_pks, pinned=bool(ids)):
            return Response({"detail": detail}, status=400)

        session_id = str(uuid.uuid4())
        task = BulkOnlineTagTask(
            comic_pks=comic_pks,
            session_id=session_id,
            sources=tuple(sources),
            mode=data["mode"],
            effort=self._resolve_effort(data, defaults),
            prompts_mode=data["prompts_mode"],
            ids=ids,
            rematch=data["rematch"],
            **self._resolve_flags(data, defaults),
        )
        LIBRARIAN_QUEUE.put(task)
        return Response(
            {
                "session_id": session_id,
                "comic_count": len(comic_pks),
                "skipped": self.skipped_read_only,
            },
            status=HTTP_202_ACCEPTED,
        )


class AdminOnlineTagAbortView(AdminAPIView):
    """
    Pause the in-flight online tagging scan (DELETE on the tag-session URL).

    Stops the scan between comics; comics already tagged keep their tags and the
    rest are left resumable via the resume descriptor the daemon persists.
    """

    @extend_schema(responses={202: DetailSerializer})
    def delete(self, _request, session_id):
        """Enqueue an abort (pause) task for the running scan."""
        LIBRARIAN_QUEUE.put(OnlineTagAbortTask(session_id=session_id))
        return Response({"detail": "Pause signal sent."}, status=HTTP_202_ACCEPTED)


def _resume_task_params(resume: dict) -> dict:
    """
    Sanitize a stored resume descriptor into ``BulkOnlineTagTask`` kwargs.

    ``sources`` round-trips through JSON as a list; the task wants a tuple, and
    the pinned ``ids`` want int values. A resume descriptor persists to a
    file-based cache, so one written by an older Codex may carry keys a task
    field no longer accepts (e.g. the removed ``auto_threshold`` and ``dry_run``
    knobs) — drop unknown keys so resuming across an upgrade rebuilds the task
    instead of raising ``TypeError``.
    """
    params = dict(resume.get("params") or {})
    params["sources"] = tuple(params.get("sources") or ())
    params["ids"] = {
        str(source): int(issue_id)
        for source, issue_id in (params.get("ids") or {}).items()
    }
    valid_fields = {f.name for f in fields(BulkOnlineTagTask)}
    return {k: v for k, v in params.items() if k in valid_fields}


class AdminOnlineTagResumeView(AdminAPIView):
    """Resume a paused/interrupted scan over the comics it never reached."""

    @extend_schema(request=None, responses={202: OnlineTagResumedSerializer})
    def post(self, _request):
        """Rebuild a scan task from the stored resume descriptor and enqueue it."""
        if get_active_scan_id():
            return Response(
                {"detail": "A tagging scan is already running."},
                status=HTTP_409_CONFLICT,
            )
        resume = get_resume_state()
        remaining = resume.get("remaining_pks") if resume else None
        if not resume or not remaining:
            return Response({"detail": "Nothing to resume."}, status=400)

        params = _resume_task_params(resume)
        defaults = ComicboxTaggingDefaults.objects.filter(pk=1).first()
        configured = frozenset(configured_sources(defaults))
        # A key removed since the pause would fail the scan in the daemon.
        if detail := _unkeyed_detail(params.get("sources", ()), configured):
            return Response({"detail": detail}, status=400)
        session_id = str(uuid.uuid4())
        task = BulkOnlineTagTask(
            comic_pks=frozenset(remaining), session_id=session_id, **params
        )
        LIBRARIAN_QUEUE.put(task)
        return Response(
            {"session_id": session_id, "comic_count": len(remaining)},
            status=HTTP_202_ACCEPTED,
        )


class AdminOnlineTagDismissView(AdminAPIView):
    """Clear the status-table snapshot and resume descriptor."""

    @extend_schema(request=None, responses={202: DetailSerializer})
    def post(self, _request):
        """Enqueue a dismiss task (leaves pending prompts intact)."""
        LIBRARIAN_QUEUE.put(OnlineTagDismissTask())
        return Response({"detail": "Dismiss signal sent."}, status=HTTP_202_ACCEPTED)


def _file_cover_status(pk: int) -> FileCoverStatus:
    """Classify the comic's thumb without reading it."""
    cover_path = CoverPathMixin.get_cover_path(pk, custom=False)
    try:
        size = cover_path.stat().st_size
    except OSError:
        return FileCoverStatus.PENDING
    if size:
        return FileCoverStatus.READY
    if CoverPathMixin.is_cover_pending(cover_path):
        return FileCoverStatus.PENDING
    return FileCoverStatus.FAILED


def _prompt_pk(prompt: Mapping[str, Any]) -> int | None:
    """Return the representative's pk: the comic the candidates were scored against."""
    pk = prompt.get("pk")
    if pk is None and (comics := prompt.get("comics")):
        pk = comics[0].get("pk")
    return pk if isinstance(pk, int) else None


def _file_cover(
    pk: int | None, updated_ats: Mapping[int, datetime]
) -> dict[str, Any] | None:
    """Return one prompt's ``file_cover``, or ``None`` when its comic is gone."""
    if pk is None or (updated_at := updated_ats.get(pk)) is None:
        return None
    return {
        "pk": pk,
        # The browser's own cover ``?ts=`` convention.
        "mtime": int(updated_at.timestamp() * 1000),
        "status": _file_cover_status(pk),
    }


def _with_file_covers(prompts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """
    Return copies of the prompts, each carrying its own comic's cover.

    Derived when the list is served rather than stored in the prompt, so
    prompts cached by an older Codex get one too and the cached shape the
    answer path reads never changes. Sends the pk and mtime, not a URL: the
    frontend owns URL building. One query for the whole list.
    """
    prompt_pks = tuple(_prompt_pk(prompt) for prompt in prompts)
    pks = frozenset(pk for pk in prompt_pks if pk is not None)
    updated_ats = (
        dict(Comic.objects.filter(pk__in=pks).values_list("pk", "updated_at"))
        if pks
        else {}
    )
    return [
        {**prompt, "file_cover": _file_cover(pk, updated_ats)}
        for prompt, pk in zip(prompts, prompt_pks, strict=True)
    ]


class AdminOnlineTagPromptsView(AdminAPIView):
    """List every pending deferred prompt (independent of any running scan)."""

    @extend_schema(responses=OnlineTagPromptsSerializer)
    def get(self, _request):
        """Return all pending prompts from the cache, with each file's cover."""
        prompts = _with_file_covers(list(get_pending_prompts().values()))
        return Response({"prompts": prompts})


class AdminOnlineTagPromptResponseView(AdminAPIView):
    """Resolve a single deferred prompt by fingerprint."""

    @staticmethod
    def _manual_ids(raw_ids: Mapping[str, str]) -> dict[str, int]:
        """
        Parse a ``manual`` answer's ids, entered beside their sources.

        The answer when no candidate was right: the issue the admin found,
        by id or URL, for one source or several. Raises ``ValueError`` with
        a user-facing message.
        """
        entered = _entered_ids(raw_ids)
        if not entered:
            msg = "Enter an issue ID or URL for at least one source."
            raise ValueError(msg)
        defaults = ComicboxTaggingDefaults.objects.filter(pk=1).first()
        return _parse_source_ids(entered, frozenset(configured_sources(defaults)))

    @classmethod
    def _payload(cls, data: Mapping[str, Any]) -> Any:
        """
        Return the answer's payload as the daemon takes it.

        A pick is its candidate's index. A ``manual`` answer with ids is
        ``{source: issue_id}``; one sent the older way, as a
        ``source:id`` string, passes as it came.
        """
        payload = data.get("payload") or None
        match data["action"]:
            case "manual" if data.get("ids") or not payload:
                return cls._manual_ids(data.get("ids") or {})
            case "choose" if payload:
                with contextlib.suppress(ValueError):
                    payload = int(payload)
            case _:
                pass
        return payload

    @extend_schema(
        request=OnlineTagPromptResponseSerializer, responses={202: DetailSerializer}
    )
    def post(self, request, fingerprint):
        """Enqueue a prompt response task."""
        serializer = OnlineTagPromptResponseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        chosen_volume_id = None
        if data.get("chosen_volume_id"):
            with contextlib.suppress(ValueError):
                chosen_volume_id = int(data["chosen_volume_id"])

        try:
            payload = self._payload(data)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        task = OnlineTagPromptResponseTask(
            prompt_fingerprint=fingerprint,
            action=data["action"],
            payload=payload,
            chosen_volume_id=chosen_volume_id,
        )
        LIBRARIAN_QUEUE.put(task)
        return Response({"detail": "Prompt response queued."}, status=HTTP_202_ACCEPTED)


class AdminOnlineTagSkipAllPromptsView(AdminAPIView):
    """Skip every pending deferred prompt in one shot."""

    @extend_schema(request=None, responses={202: DetailSerializer})
    def post(self, _request):
        """Enqueue a skip-all-prompts task."""
        LIBRARIAN_QUEUE.put(OnlineTagSkipAllPromptsTask())
        return Response({"detail": "Skip-all signal sent."}, status=HTTP_202_ACCEPTED)
