"""
Dump page bookmarks into the user-data sidecar.

Split out of :mod:`codex.user_data.dump`, on the pattern of
:mod:`codex.user_data.dump_settings_reader`. Each registered user's
bookmarks are kept, keyed by the comic's path and the page, so they bind
again to a rebuilt database. Anonymous sessions' bookmarks are left out,
as their read states are.

The table is ``page_bookmarks``: the sidecar name ``bookmarks`` is the read
states of a backup written before 0067, and keeps that meaning.

The restore lives in :mod:`codex.user_data.restore_page_bookmarks`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from loguru import logger

if TYPE_CHECKING:
    from codex.models.bookmark import Bookmark
    from codex.user_data.store import SidecarStore

PAGE_BOOKMARKS_TABLE: Final = "page_bookmarks"
PAGE_BOOKMARKS_KEY: Final = ("username", "comic_path", "page")


def serialize_page_bookmark(bookmark: Bookmark) -> dict[str, Any] | None:
    """Name the bookmark's owner and comic; None for an anonymous session's."""
    if (user := bookmark.user) is None:
        return None
    created_at = bookmark.created_at
    return {
        "username": user.username,
        "comic_path": str(bookmark.comic.path),
        "page": bookmark.page,
        "name": bookmark.name,
        "created_at": None if created_at is None else created_at.isoformat(),
    }


def dump_page_bookmarks(store: SidecarStore) -> int:
    """
    Write every registered user's page bookmarks; return the rows kept.

    Oldest first: a comic whose path several libraries share has one
    sidecar row per page, and its most recently made bookmark is kept.
    """
    from codex.models.bookmark import Bookmark

    queryset = (
        Bookmark.objects.filter(user__isnull=False)
        .select_related("user", "comic")
        .order_by("created_at", "pk")
    )
    kept = set()
    for bookmark in queryset:
        try:
            if (data := serialize_page_bookmark(bookmark)) is None:
                continue
            store.upsert(PAGE_BOOKMARKS_TABLE, PAGE_BOOKMARKS_KEY, data)
        except Exception:
            logger.exception(f"Sidecar dump failed for Bookmark pk={bookmark.pk}")
            continue
        kept.add(tuple(data[column] for column in PAGE_BOOKMARKS_KEY))
    return len(kept)
