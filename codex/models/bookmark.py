"""Bookmark model: a page a reader marked in a comic."""

from django.conf import settings
from django.contrib.sessions.models import Session
from django.db.models import (
    CASCADE,
    ForeignKey,
    PositiveSmallIntegerField,
    Q,
    UniqueConstraint,
)

from codex.choices.limits import BOOKMARK_NAME_MAX_LENGTH
from codex.models.base import BaseModel
from codex.models.comic import Comic
from codex.models.fields import CleaningCharField
from codex.models.read_state import cascade_if_user_null

__all__ = ("Bookmark",)


class Bookmark(BaseModel):
    """
    One owner's mark on one page of a comic, with an optional name.

    Owned as a read state is: by a user, or by an anonymous session whose
    rows the user adopts at login. One per page per owner.
    """

    user = ForeignKey(
        settings.AUTH_USER_MODEL, db_index=True, on_delete=CASCADE, null=True
    )
    session = ForeignKey(
        Session, db_index=True, on_delete=cascade_if_user_null, null=True
    )
    comic = ForeignKey(Comic, db_index=True, on_delete=CASCADE)
    page = PositiveSmallIntegerField()
    # Typed by its owner. Empty means unnamed; the reader shows "Page N".
    name = CleaningCharField(
        max_length=BOOKMARK_NAME_MAX_LENGTH, blank=True, default=""
    )

    class Meta(BaseModel.Meta):
        """Constraints."""

        # One bookmark per owner per page. Partial, as on ``ReadState``:
        # SQL treats NULLs in a unique index as distinct, so each owner
        # column is constrained only where it is set. Owner first, so the
        # same indexes serve the only listing, one owner's bookmarks in
        # one comic.
        constraints = (
            UniqueConstraint(
                fields=("user", "comic", "page"),
                condition=Q(user__isnull=False),
                name="unique_bookmark_user_comic_page",
            ),
            UniqueConstraint(
                fields=("session", "comic", "page"),
                condition=Q(session__isnull=False),
                name="unique_bookmark_session_comic_page",
            ),
        )
