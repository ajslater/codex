"""Read state filters and the request owner, shared by the read state views."""

from abc import ABC
from typing import TYPE_CHECKING

from django.db.models import Exists, OuterRef
from django.db.models.query_utils import Q

from codex.models import ReadState
from codex.views.auth import AuthMixin, GroupACLMixin

if TYPE_CHECKING:
    from rest_framework.request import Request

    from codex.models import BrowserCollectionModel


class ReadStateFilterMixin(GroupACLMixin, ABC):
    """Read state filter methods."""

    if TYPE_CHECKING:
        request: Request

    def init_read_state_filter(self) -> None:
        """Initialize the rs_annotation_data."""
        self._rs_rels: dict[BrowserCollectionModel, str] = {}
        self._rs_filters: dict[BrowserCollectionModel, Q] = {}

    def get_rs_rel(self, model):
        """Create read state relation."""
        if model not in self._rs_rels:
            rel_prefix = self.get_rel_prefix(model)
            self._rs_rels[model] = rel_prefix + "readstate"
        return self._rs_rels[model]

    def get_my_read_state_filter(self, rs_rel) -> Q:
        """Get a filter for my session or user defined read states."""
        if self.request.user and self.request.user.is_authenticated:
            key = f"{rs_rel}__user"
            value = self.request.user
        else:
            session_key = self.request.session.session_key
            if not session_key:
                # An anonymous visitor with no established session owns no
                # read states. Returning the raw ``session_id IS NULL`` filter
                # here would match *every* authenticated user's read states
                # (their ``session_id`` is NULL), leaking read state and
                # progress across users. Match nothing instead; a session key
                # is created only when the visitor actually writes a read state.
                #
                # The never-match must stay relation-scoped and free of empty
                # ``__in`` lookups. Django compiles ``pk__in=()`` to its
                # internal ``EmptyResultSet``, which a ``WHERE`` clause and an
                # aggregate ``filter=`` both absorb -- but this Q is also used
                # as a ``FilteredRelation`` join condition (see
                # ``OPDS2ProgressionView._get_read_state_query`` and
                # ``BrowserAnnotateOrderView.alias_my_read_state``), and there it
                # collapses the whole query to zero rows rather than the join.
                # No read state row ever carries an empty ``session_id``: session
                # keys are 32 character strings and the column is otherwise
                # NULL, so this matches nothing in every context.
                #
                # Not ``session_id__isnull=True``: in a ``WHERE`` context that
                # inverts the meaning and hands a session-less visitor every
                # user-owned read state.
                return Q(**{f"{rs_rel}__session_id": ""})
            key = f"{rs_rel}__session"
            value = session_key
        my_read_states_kwargs = {key: value}
        return Q(**my_read_states_kwargs)

    def get_my_finished_read_state_exists(self, model) -> Exists:
        """
        Build a correlated probe for my finished read state on the comic row.

        Correlates on the queryset's comic pk (``rel_prefix + pk``), so on
        collection querysets it binds to the same joined comic row as the
        other comic-relation filters in the combined ``.filter()`` call —
        preserving the "one comic satisfies all conditions" semantics.
        """
        outer_pk = self.get_rel_prefix(model) + "pk"
        if self.request.user and self.request.user.is_authenticated:
            my = Q(user=self.request.user)
        elif session_key := self.request.session.session_key:
            my = Q(session=session_key)
        else:
            # No session owns nothing. Same never-match as
            # ``get_my_read_state_filter``: ``session=None`` would match every
            # user-owned row, and an empty ``__in`` inside an ``Exists``
            # risks ``EmptyResultSet``.
            my = Q(session_id="")
        return Exists(
            ReadState.objects.filter(my, comic=OuterRef(outer_pk), finished=True)
        )


class OwnerFilterMixin(AuthMixin):
    """The request's owner: its user, else its session."""

    def get_owner_filter(self) -> dict[str, int | str | None]:
        """Return the owner as model filter kwargs, minting a session if needed."""
        if self.request.user.is_authenticated:
            return {"user_id": self.request.user.pk}
        return {"session_id": self._ensure_session_key()}
