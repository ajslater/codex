"""OPDS Browser View."""

from collections.abc import MutableMapping, Sequence
from functools import cached_property
from typing import Any, override

from loguru import logger
from rest_framework.throttling import BaseThrottle

from codex.models.readinglist import ReadingList
from codex.models.settings import ClientChoices, SettingsBrowser
from codex.throttling import ScopedRateThrottle
from codex.views.browser.browser import BrowserView
from codex.views.const import FOLDER_COLLECTION
from codex.views.mixins import UserActiveMixin
from codex.views.opds.saved_views import OPDSSavedView, opds_saved_view
from codex.views.opds.settings import OPDSBrowserSettingsMixin
from codex.views.settings import SETTINGS_BROWSER_SELECT_RELATED


class OPDSBrowserView(OPDSBrowserSettingsMixin, UserActiveMixin, BrowserView):
    """
    OPDS Browser View.

    An OPDS feed is a function of its URL. Its params are the factory
    defaults plus this request's validated query, never the saved settings
    row: a link must not inherit the filters, search or list an earlier
    link set, and one device's browsing must not change another's. Only the
    route is still recorded, for the ``up`` link.
    """

    throttle_classes: Sequence[type[BaseThrottle]] = (ScopedRateThrottle,)
    throttle_scope = "opds"

    @override
    def init_params(self) -> MutableMapping[str, Any]:
        """Return the factory params with this request's validated query on top."""
        serializer = self.input_serializer_class(data=self.request.GET)
        serializer.is_valid(raise_exception=True)
        params = self.get_browser_factory_params()
        params.update(serializer.validated_data)
        # The stored route, so ``params`` queues a new one for the up link.
        params["last_route"] = dict(self.get_last_route())
        return params

    @override
    def save_params_to_settings(
        self, params, *, defer_last_route: bool = False
    ) -> None:
        """Save nothing: OPDS params are request-local."""
        del params, defer_last_route

    def user_lists(self) -> tuple[tuple[int, str], ...]:
        """
        Return ``(pk, name)`` for each non-empty reading list of the user's own.

        Ordered by name. Empty for anonymous sessions, who own no lists.
        The v1 and v2 start pages both build their list entries from this.
        """
        user = self.request.user
        if not user or not user.is_authenticated:
            return ()
        return tuple(
            ReadingList.objects.filter(
                user=user, entries__comic__isnull=False, entries__ignored=False
            )
            .distinct()
            .order_by("name", "pk")
            .values_list("pk", "name")
        )

    @cached_property
    def opds_saved_views(self) -> tuple[OPDSSavedView, ...]:
        """
        Return the saved views the user placed on the OPDS start pages.

        Ordered by name, after the reading lists. Empty for anonymous
        sessions, whose views OPDS clients can never share. A folders view
        is hidden while Folder View is off. A view that cannot be built is
        logged and skipped, so it costs only its own entry.
        """
        user = self.request.user
        if not user or not user.is_authenticated:
            return ()
        rows = (
            SettingsBrowser.objects.filter(
                user=user, client=ClientChoices.API, opds_start=True
            )
            .exclude(name="")
            .select_related(*SETTINGS_BROWSER_SELECT_RELATED)
            .order_by("name", "pk")
        )
        folder_view = bool(self.admin_flags.get("folder_view"))
        views = []
        for row in rows:
            if row.top_collection == FOLDER_COLLECTION and not folder_view:
                continue
            try:
                views.append(opds_saved_view(row))
            except Exception:
                logger.exception(f"Building OPDS saved view {row.pk}")
        return tuple(views)
