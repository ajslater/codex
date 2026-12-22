"""Sends notifications to connections, reading from a queue."""

from collections.abc import Collection, Iterable
from datetime import datetime

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.expressions import F
from django.utils import timezone as django_timezone

from codex.choices.notifications import Notifications
from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.notifier.tasks import NotifierTask
from codex.models import Comic, ReadState
from codex.views.auth import GroupACLMixin

_READ_STATE_UPDATE_FIELDS = frozenset(
    {
        "page",
        "finished",
    }
)


class ReadStateUpdateMixin(GroupACLMixin):
    """Update read states."""

    # Used by the clerk thread and the read state views.

    @staticmethod
    def _normalize_comic_pks(comic_pks) -> tuple[int, ...]:
        """
        Coerce QuerySet / Iterable inputs to a tuple of pks.

        Browser callers (``codex/views/browser/read_state.py``) pass a
        ``Comic`` ``QuerySet``; the clerk thread passes a tuple
        already. Forcing the QuerySet here costs one ``SELECT pk``
        but lets the rest of the flow do set arithmetic without
        re-evaluating Django expressions.
        """
        if isinstance(comic_pks, tuple):
            return comic_pks
        if hasattr(comic_pks, "values_list"):
            return tuple(comic_pks.values_list("pk", flat=True))
        return tuple(comic_pks)

    @classmethod
    def _get_existing_read_states_for_update(
        cls, auth_filter, comic_pks: Collection[int], updates
    ) -> tuple:
        # Get existing read states
        query_filter = Q(**auth_filter) & Q(comic__in=comic_pks)
        existing_read_states = ReadState.objects.filter(query_filter)
        if updates.get("page") is not None:
            existing_read_states = existing_read_states.annotate(
                page_count=F("comic__page_count")
            )

        update_fields = (set(updates.keys()) & _READ_STATE_UPDATE_FIELDS) | {
            "updated_at"
        }
        # ``comic_id`` is loaded so the caller can build the
        # covered-pk set without a second SELECT.
        only_fields = (*update_fields, "pk", "comic_id")

        existing_read_states = existing_read_states.only(*only_fields)
        return existing_read_states, update_fields

    @classmethod
    def _prepare_read_state_updates(
        cls, existing_read_states: Iterable, updates, now: datetime
    ) -> tuple[list, set[int]]:
        """
        Build the bulk_update objects and track covered comic ids.

        Returning the comic-id set lets the caller compute "missing"
        without a second SELECT — the create-path query only fires when
        phase 1 didn't already cover every input pk.
        """
        update_read_states = []
        covered_comic_ids: set[int] = set()
        for read_state in existing_read_states:
            cls._update_read_states_validate_page(read_state, updates)
            for key, value in updates.items():
                setattr(read_state, key, value)
            # Single Python timestamp for the whole batch — bulk_update
            # otherwise emits ``NOW()`` per row in the generated CASE
            # WHEN, which is correct but redundant. A constant is also
            # easier to reason about for tests / mocks.
            read_state.updated_at = now
            update_read_states.append(read_state)
            covered_comic_ids.add(read_state.comic_id)
        return update_read_states, covered_comic_ids

    @staticmethod
    def _update_read_states_validate_page(read_state, updates) -> None:
        """Force read state page into valid range."""
        page = updates.get("page")
        if page is None:
            return
        max_page = read_state.page_count + 1
        page = max(min(page, max_page), 0)
        if page == max_page:
            # Auto finish on read state last page
            read_state.finished = True
        updates["page"] = page

    @staticmethod
    def _notify_library_changed(uid) -> None:
        """Notify one user that their library changed."""
        group = f"user_{uid}"
        task = NotifierTask(Notifications.READ_STATE, group)
        LIBRARIAN_QUEUE.put(task)

    @classmethod
    def _update_read_states(
        cls, auth_filter, comic_pks: Collection[int], updates, now: datetime
    ) -> tuple[int, set[int]]:
        """Update existing read states; return (count, covered_comic_ids)."""
        if not updates:
            return 0, set()

        existing_read_states, update_fields = cls._get_existing_read_states_for_update(
            auth_filter, comic_pks, updates
        )
        update_read_states, covered = cls._prepare_read_state_updates(
            existing_read_states, updates, now
        )
        count = len(update_read_states)
        if count:
            ReadState.objects.bulk_update(update_read_states, tuple(update_fields))
        return count, covered

    @classmethod
    def _get_comics_without_read_states(cls, missing_comic_pks: Collection[int]):
        """Pk-only Comic queryset for the create path."""
        # Phase 1 already proved these pks have no matching read state
        # for the auth_filter, so the previous ``~Q(readstate__user_id=...)``
        # subquery is redundant — one straight pk lookup suffices.
        return Comic.objects.filter(pk__in=missing_comic_pks).only("pk")

    @classmethod
    def _prepare_read_state_creates(
        cls, create_read_state_comics, auth_filter, updates
    ) -> list:
        # Prepare creates
        create_read_states = []
        for comic in create_read_state_comics:
            read_state = ReadState(comic=comic, **auth_filter, **updates)
            create_read_states.append(read_state)
        return create_read_states

    @classmethod
    def _create_read_states(
        cls, auth_filter, missing_comic_pks: Collection[int], updates
    ) -> int:
        """Create new read states for comics that don't have one yet."""
        if not updates or not missing_comic_pks:
            return 0

        create_read_state_comics = cls._get_comics_without_read_states(
            missing_comic_pks
        )
        create_read_states = cls._prepare_read_state_creates(
            create_read_state_comics, auth_filter, updates
        )
        count = len(create_read_states)
        if count:
            # ``bulk_create`` here is a plain INSERT path; no UPSERT.
            # ``bulk_create(update_conflicts=True)`` is not an option:
            # the owner columns are unique only under a *partial* index
            # (``WHERE user_id IS NOT NULL``), and Django emits a bare
            # ``ON CONFLICT(user_id, comic_id) DO UPDATE``
            # (``sqlite3/operations.py::on_conflict_suffix_sql``) with no
            # predicate, which SQLite refuses to match to a partial
            # index. The two-pass design plus the retry below is what
            # handles a concurrent writer instead.
            ReadState.objects.bulk_create(create_read_states)
        return count

    @classmethod
    def _create_read_states_once(
        cls,
        auth_filter,
        missing_comic_pks: Collection[int],
        updates,
        now: datetime,
    ) -> int:
        """
        Create the missing read states, yielding to whoever got there first.

        Phase 1 proved these comics had no read state for this owner, but
        nothing holds a lock between then and the INSERT: the sync web
        PATCH, the flood-delayed clerk thread and OPDS progression all
        write the same rows. Since the partial unique constraints landed,
        the loser of that race gets an ``IntegrityError`` rather than a
        second row — which the clerk thread would swallow, losing the
        page write.

        The savepoint rolls the whole batch back, so the retry re-runs
        phase 1 over the same pks (updating whatever the winner just
        inserted) and inserts only what is still absent. One retry: a
        second collision would need yet another writer inside the
        microseconds between, and it is louder to raise than to loop.
        """
        if not missing_comic_pks:
            return 0
        try:
            with transaction.atomic():
                return cls._create_read_states(auth_filter, missing_comic_pks, updates)
        except IntegrityError:
            pass
        update_count, covered = cls._update_read_states(
            auth_filter, missing_comic_pks, updates, now
        )
        still_missing = set(missing_comic_pks) - covered
        create_count = cls._create_read_states(auth_filter, still_missing, updates)
        return update_count + create_count

    @classmethod
    def update_read_states(cls, auth_filter, comic_pks, updates) -> int:
        """Update a user read state."""
        if not updates:
            return 0
        comic_pks = cls._normalize_comic_pks(comic_pks)
        if not comic_pks:
            return 0

        # "Mark Unread" is a bare ``{"finished": False}`` — the browser card
        # menu and the select-many toolbar both send nothing else, and the
        # reader only ever sends ``finished: True``. Rewind the page with it:
        # otherwise the old position survives, ``annotate_progress`` still
        # reports it, and a comic the user just marked unread keeps rendering
        # as nearly finished.
        #
        # It has to happen here rather than in the client. ``ReadStateView``
        # validates every recursive (non-comic) target through
        # ``ReadStateFinishedSerializer``, whose ``fields`` is ``("finished",)``
        # — so a ``page`` sent from the browser is dropped on exactly the
        # containers bulk mark-unread is used on.
        #
        # Copy rather than mutate: ``updates`` is shared across the update and
        # create phases below, and the caller's dict is not ours.
        mark_unread = updates.get("finished") is False and "page" not in updates
        if mark_unread:
            updates = {**updates, "page": 0}

        # Single Python timestamp for the whole batch — both phases
        # share it so ``updated_at`` stays consistent across the
        # update + create halves of the operation.
        now = django_timezone.now()

        # One transaction for both phases: the create path's savepoint
        # retry needs an outer atomic block to roll back into, and a
        # reader never sees the update half without the create half.
        with transaction.atomic():
            update_count, covered = cls._update_read_states(
                auth_filter, comic_pks, updates, now
            )
            # Skip the create-path SELECT entirely when phase 1 already
            # covered every input pk — the hot path on a sequential read
            # (page 2..N of one comic) hits this branch every time after
            # the first read state is created.
            #
            # Mark Unread never creates. ``page`` is nullable with no default
            # and ``finished`` defaults to False, so a row holding ``page=0,
            # finished=False`` is indistinguishable from no row at all: the
            # UNREAD filter is ``~(mine & finished=True)`` and matches both,
            # IN_PROGRESS needs ``page__gt=0`` and matches neither, and
            # ``annotate_progress`` coalesces a null page to 0. Creating them
            # would write one row per never-opened comic in the target — 497
            # of them for a 500-issue publisher with 3 read.
            missing_pks = set() if mark_unread else set(comic_pks) - covered
            create_count = cls._create_read_states_once(
                auth_filter, missing_pks, updates, now
            )

        count = update_count + create_count
        if count:
            uid = next(iter(auth_filter.values()))
            cls._notify_library_changed(uid)
        return count
