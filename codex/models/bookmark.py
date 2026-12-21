"""Bookmark model: a page a reader marked in a comic."""

from django.conf import settings
from django.db.models import (
    CASCADE,
    ForeignKey,
    PositiveSmallIntegerField,
    UniqueConstraint,
)

from codex.choices.limits import BOOKMARK_NAME_MAX_LENGTH
from codex.models.base import BaseModel
from codex.models.comic import Comic
from codex.models.fields import CleaningCharField

__all__ = ("Bookmark",)


class Bookmark(BaseModel):
    """
    One user's mark on one page of a comic, with an optional name.

    Unlike a read state it always has a user: a visitor who is not logged in
    has no bookmarks. One per page per user.
    """

    user = ForeignKey(settings.AUTH_USER_MODEL, db_index=True, on_delete=CASCADE)
    comic = ForeignKey(Comic, db_index=True, on_delete=CASCADE)
    page = PositiveSmallIntegerField()
    # Typed by its user. Empty means unnamed; the reader shows "Page N".
    name = CleaningCharField(
        max_length=BOOKMARK_NAME_MAX_LENGTH, blank=True, default=""
    )

    class Meta(BaseModel.Meta):
        """Constraints."""

        # One bookmark per user per page. User first, so the same index
        # serves the only listing, one user's bookmarks in one comic.
        constraints = (
            UniqueConstraint(
                fields=("user", "comic", "page"),
                name="unique_bookmark_user_comic_page",
            ),
        )
