"""
Restore page bookmarks from the user-data sidecar.

Split out of :mod:`codex.user_data.restore`. Each row goes back to its user,
on every comic at its path, as a read state does. A row whose user or comic
is gone is skipped. A backup written before page bookmarks were kept has
none, and restores as it did.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from codex.user_data.dump_page_bookmarks import PAGE_BOOKMARKS_TABLE
from codex.user_data.identifiers import watched_path_pks

if TYPE_CHECKING:
    from codex.user_data.restore_shelves import RestoreReport
    from codex.user_data.store import SidecarStore


def restore_page_bookmarks(
    store: SidecarStore, report: RestoreReport, *, dry_run: bool
) -> None:
    """Restore every user's page bookmarks with their names."""
    from django.contrib.auth import get_user_model

    from codex.models.bookmark import Bookmark
    from codex.models.comic import Comic

    user_model = get_user_model()
    for row in store.fetchall(PAGE_BOOKMARKS_TABLE):
        if dry_run:
            report.note_written(PAGE_BOOKMARKS_TABLE)
            continue
        user = user_model.objects.filter(username=row["username"]).first()
        if user is None:
            report.note_skipped(
                PAGE_BOOKMARKS_TABLE, f"missing user {row['username']!r}"
            )
            continue
        comic_pks = watched_path_pks(Comic, row["comic_path"])
        if not comic_pks:
            report.note_skipped(
                PAGE_BOOKMARKS_TABLE, f"missing comic {row['comic_path']!r}"
            )
            continue
        for comic_pk in comic_pks:
            bookmark, _ = Bookmark.objects.update_or_create(
                user=user,
                comic_id=comic_pk,
                page=row["page"],
                defaults={"name": row["name"] or ""},
            )
            if row["created_at"]:
                # ``auto_now_add`` ignores a value passed to ``create``.
                Bookmark.objects.filter(pk=bookmark.pk).update(
                    created_at=row["created_at"]
                )
        report.note_written(PAGE_BOOKMARKS_TABLE)
