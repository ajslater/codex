"""ReadState filter view methods."""

from django.db.models import Q

from codex.views.browser.validate import BrowserValidateView
from codex.views.read_state import ReadStateFilterMixin


class BrowserFilterReadStateView(ReadStateFilterMixin, BrowserValidateView):
    """Read state filter view methods."""

    def __init__(self, *args, **kwargs) -> None:
        """Initialize the read state filter."""
        self.init_read_state_filter()
        super().__init__(*args, **kwargs)

    def get_read_state_filter(self, model):
        """Build read state query."""
        choice: str = self.params.get("filters", {}).get("read_state", "")
        if choice:
            rs_rel = self.get_rs_rel(model)
            my_read_state_filter = self.get_my_read_state_filter(rs_rel)
            my_finished_filter = my_read_state_filter & Q(
                **{f"{rs_rel}__finished": True}
            )
            if choice == "READ":
                read_state_filter = my_finished_filter
            elif choice == "UNREAD":
                # UNREAD means "*I* have not finished it" — the negation of
                # my own finished read state, including comics I've never
                # opened. Not ``Q(readstate=None)``, which tests for *any*
                # user's read state. Not ``~my_finished_filter`` either:
                # negating a multi-valued ``Q`` compiles each condition to
                # its own EXISTS, so "some read state is mine" and "some
                # read state is finished" can be two different rows, and
                # another user finishing a comic I'm reading hid it from
                # me. The correlated probe keeps identity and ``finished``
                # in one subquery.
                read_state_filter = ~Q(self.get_my_finished_read_state_exists(model))
            else:  # IN_PROGRESS
                read_state_filter = (
                    my_read_state_filter
                    & Q(**{f"{rs_rel}__finished__in": (False, None)})
                    & Q(**{f"{rs_rel}__page__gt": 0})
                )
        else:
            read_state_filter = Q()
        return read_state_filter
