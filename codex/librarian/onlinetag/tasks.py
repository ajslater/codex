"""Online tagging tasks."""

from dataclasses import dataclass, field
from typing import Any

from codex.librarian.onlinetag.sources import SUPPORTED_SOURCES
from codex.librarian.tasks import LibrarianTask


class OnlineTagTask(LibrarianTask):
    """Base task for online tagging thread."""


@dataclass
class BulkOnlineTagTask(OnlineTagTask):
    """Start an online tagging session for a set of comics."""

    comic_pks: frozenset[int]
    session_id: str
    sources: tuple[str, ...] = SUPPORTED_SOURCES
    mode: str = "auto"
    prompts_mode: str = "ask"
    # How much API budget a comic may spend against a source that fans
    # out per candidate, which today means Comic Vine alone (Metron and
    # VerseDB ignore it). Empty leaves the choice to comicbox, which is
    # what lets it spare a large run.
    effort: str = ""
    delete_original: bool = False
    # Query every source per comic and merge (comicbox first_wins=False)
    # instead of stopping at the first match. ``sources`` order decides who
    # wins where they disagree: the first listed.
    merge_all_sources: bool = False
    # Rename each written archive to the comicbox filename scheme.
    rename: bool = False
    # Pinned issue ids by source for a single-comic session. A pinned source
    # fetches that issue directly; the rest of ``sources`` search as usual, so
    # one session mixes tag-by-id and search and merges both results.
    ids: dict[str, int] = field(default_factory=dict)
    # Search every unpinned source, even one whose issue id the comic already
    # holds, rather than fetching that stored id again (comicbox rematch).
    rematch: bool = False


@dataclass
class OnlineTagAbortTask(OnlineTagTask):
    """Abort an online tagging session."""

    session_id: str = ""


@dataclass
class OnlineTagPromptResponseTask(OnlineTagTask):
    """Admin response to a deferred online tagging prompt (keyed by fingerprint)."""

    prompt_fingerprint: str = ""
    action: str = "skip"
    payload: Any = None
    chosen_volume_id: int | None = None


@dataclass
class OnlineTagSkipAllPromptsTask(OnlineTagTask):
    """Skip every pending deferred prompt in one shot."""


@dataclass
class OnlineTagDismissTask(OnlineTagTask):
    """Clear the status-table snapshot and resume descriptor."""
