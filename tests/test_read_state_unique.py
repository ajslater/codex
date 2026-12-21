"""
One read state per owner per comic, now enforced by the database.

``unique_together = (user, session, comic)`` could not enforce it: both
owner columns are nullable and SQL treats NULLs in a unique index as
distinct, so a reader's row and a second copy of it were equally legal.
Two writers for the same comic — a queued page turn and a synchronous
mark-read — could each pass the writer's "does a row exist" pass and each
insert.

These pin the partial constraints, and the write path's behavior when it
loses that race: the row it meant to insert is already there, so it
updates that one instead of failing.
"""

import shutil
from datetime import timedelta
from typing import Final, override

import pytest
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone as django_timezone

from codex.librarian.clerk.read_state import ReadStateUpdateMixin
from codex.models import (
    Comic,
    Imprint,
    Library,
    Publisher,
    ReadState,
    Series,
    Volume,
)
from tests.tmp_dirs import tmp_dir

_TMP_DIR: Final = tmp_dir("codex.tests.read_state_unique")
_SESSION_KEY: Final = "readstateuniquesessionkey"
_PAGE: Final = 3
_OTHER_PAGE: Final = 9
#: One row for each of two distinct owners.
_TWO_OWNERS: Final = 2


class _ReadStateTestBase(TestCase):
    """One comic, one user, one session."""

    @override
    def setUp(self) -> None:
        _TMP_DIR.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, _TMP_DIR, ignore_errors=True)
        library = Library.objects.create(path=str(_TMP_DIR))
        publisher = Publisher.objects.create(name="P")
        imprint = Imprint.objects.create(name="I", publisher=publisher)
        series = Series.objects.create(name="S", publisher=publisher, imprint=imprint)
        volume = Volume.objects.create(
            name="1", publisher=publisher, imprint=imprint, series=series
        )
        path = _TMP_DIR / "c.cbz"
        path.touch()
        self.comic = Comic.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            library=library,
            path=path,
            issue_number=1,
            name="c",
            publisher=publisher,
            imprint=imprint,
            series=series,
            volume=volume,
            size=1,
            page_count=10,
        )
        self.user = User.objects.create_user(username="reader", password="x")  # noqa: S106 # pyright: ignore[reportUninitializedInstanceVariable]
        self.session = Session.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            session_key=_SESSION_KEY,
            session_data="",
            expire_date=django_timezone.now() + timedelta(days=1),
        )


class ReadStateUniqueConstraintTests(_ReadStateTestBase):
    """The database refuses the second row."""

    def test_a_user_cannot_have_two_read_states_for_one_comic(self) -> None:
        ReadState.objects.create(user=self.user, comic=self.comic, page=1)

        with pytest.raises(IntegrityError), transaction.atomic():
            ReadState.objects.create(user=self.user, comic=self.comic, page=2)

    def test_a_session_cannot_either(self) -> None:
        ReadState.objects.create(session=self.session, comic=self.comic, page=1)

        with pytest.raises(IntegrityError), transaction.atomic():
            ReadState.objects.create(session=self.session, comic=self.comic, page=2)

    def test_a_user_row_and_a_session_row_coexist(self) -> None:
        """Two different owners, two different read states."""
        ReadState.objects.create(user=self.user, comic=self.comic, page=1)
        ReadState.objects.create(session=self.session, comic=self.comic, page=2)

        assert ReadState.objects.filter(comic=self.comic).count() == _TWO_OWNERS

    def test_two_users_coexist(self) -> None:
        other = User.objects.create_user(username="other", password="x")  # noqa: S106
        ReadState.objects.create(user=self.user, comic=self.comic, page=1)
        ReadState.objects.create(user=other, comic=self.comic, page=2)

        assert ReadState.objects.filter(comic=self.comic).count() == _TWO_OWNERS


class ReadStateCreateRaceTests(_ReadStateTestBase):
    """Losing the insert race updates the winner's row."""

    def _create_once(self, auth_filter: dict, updates: dict) -> int:
        return ReadStateUpdateMixin._create_read_states_once(  # noqa: SLF001
            auth_filter, (self.comic.pk,), updates, django_timezone.now()
        )

    def test_a_lost_race_updates_instead_of_raising(self) -> None:
        """
        The create pass ran because phase 1 found nothing.

        By the time it inserts, the other writer's row is there. Seeding
        the row first and then calling the create pass is that race with
        the timing removed.
        """
        ReadState.objects.create(
            user=self.user, comic=self.comic, page=_OTHER_PAGE, finished=False
        )

        count = self._create_once({"user_id": self.user.pk}, {"page": _PAGE})

        assert count == 1
        read_state = ReadState.objects.get(user=self.user, comic=self.comic)
        assert read_state.page == _PAGE

    def test_a_lost_session_race_updates_too(self) -> None:
        ReadState.objects.create(
            session=self.session, comic=self.comic, page=_OTHER_PAGE
        )

        count = self._create_once({"session_id": _SESSION_KEY}, {"page": _PAGE})

        assert count == 1
        assert ReadState.objects.filter(comic=self.comic).count() == 1
        assert ReadState.objects.get(comic=self.comic).page == _PAGE

    def test_an_uncontended_create_still_creates(self) -> None:
        """The retry must not be the only path that works."""
        count = self._create_once({"user_id": self.user.pk}, {"page": _PAGE})

        assert count == 1
        assert ReadState.objects.get(user=self.user, comic=self.comic).page == _PAGE

    def test_the_public_entry_point_survives_the_race(self) -> None:
        """
        ``update_read_states`` is what both writers actually call.

        The row it will collide with lands *after* its own "does one
        exist" pass, which is why that pass did not find it. Blinding
        phase 1 once puts the create pass in front of a row it never
        saw, with the timing taken out.
        """
        ReadState.objects.create(user=self.user, comic=self.comic, page=_OTHER_PAGE)

        class _BlindOnce(ReadStateUpdateMixin):
            blinded = False

            @classmethod
            @override
            def _update_read_states(cls, *args, **kwargs) -> tuple[int, set[int]]:
                if not cls.blinded:
                    cls.blinded = True
                    return 0, set()
                return super()._update_read_states(*args, **kwargs)

        count = _BlindOnce.update_read_states(
            {"user_id": self.user.pk}, (self.comic.pk,), {"page": _PAGE}
        )

        assert _BlindOnce.blinded, "phase 1 was never blinded"
        assert count == 1
        assert ReadState.objects.filter(comic=self.comic).count() == 1
        assert ReadState.objects.get(comic=self.comic).page == _PAGE
