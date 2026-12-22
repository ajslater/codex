"""
Page bookmarks follow their comic, and go with their user.

A duplicate comic folded into its twin hands its bookmarks over, each to the
user who made it, keeping the twin's on a page that user marked in both. A
bookmark always has a user: deleting the user deletes it, and the database
takes none without one.
"""

from typing import Final

import pytest
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction

from codex.librarian.scribe.importer.spelling import SpellingImporter
from codex.models import Bookmark
from tests.reader_fixtures import PASSWORD, ReaderFixture
from tests.tmp_dirs import tmp_dir

_PAGE_COUNT: Final = 20


def _marks(user: User) -> dict[tuple[int, int], str]:
    """Return a user's bookmarks as ``{(comic_pk, page): name}``."""
    return {
        (comic_id, page): name
        for comic_id, page, name in Bookmark.objects.filter(user=user).values_list(
            "comic_id", "page", "name"
        )
    }


class BookmarkCarryTests(ReaderFixture):
    """Bookmarks follow their user and their comic."""

    TMP_DIR = tmp_dir("codex.tests.bookmarks_carry")
    COMIC_PAGE_COUNT = _PAGE_COUNT

    def test_twin_merge_carries_bookmarks(self) -> None:
        stale = self._make_comic(self.library, "stale")
        other = User.objects.create_user(username="other", password=PASSWORD)
        Bookmark.objects.create(user=self.user, comic=stale, page=1, name="Stale")
        Bookmark.objects.create(user=self.user, comic=stale, page=3, name="Stale 3")
        Bookmark.objects.create(user=self.user, comic=self.comic, page=3, name="Kept")
        Bookmark.objects.create(user=other, comic=stale, page=3, name="Other")
        SpellingImporter._merge_twin(stale.pk, self.comic.pk)  # noqa: SLF001
        pk = self.comic.pk
        assert _marks(self.user) == {(pk, 1): "Stale", (pk, 3): "Kept"}
        assert _marks(other) == {(pk, 3): "Other"}
        assert not Bookmark.objects.filter(comic_id=stale.pk).exists()

    def test_no_bookmark_without_a_user(self) -> None:
        Bookmark.objects.create(user=self.user, comic=self.comic, page=1)
        self.user.delete()
        assert not Bookmark.objects.exists()
        with pytest.raises(IntegrityError), transaction.atomic():
            Bookmark.objects.create(comic=self.comic, page=1)
