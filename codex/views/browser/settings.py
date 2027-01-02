"""Browser settings views."""

from collections.abc import MutableMapping
from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from codex.collection import Collection
from codex.models.settings import (
    ClientChoices,
    SettingsBrowser,
)
from codex.serializers.browser.settings import (
    BrowserSettingsInputSerializer,
    BrowserSettingsSerializer,
)
from codex.serializers.settings import SettingsInputSerializer
from codex.views.const import COLLECTION_ORDER, FOLDER_COLLECTION, STORY_ARC_COLLECTION
from codex.views.settings import (
    BROWSER_CREATE_ARGS,
    BROWSER_FILTER_ARGS,
    SettingsBaseView,
)

# Collections whose nav owns a dedicated route (folders / story arcs); for these
# the URL collection becomes the top_collection directly during validation.
_OWN_ROUTE_COLLECTIONS = frozenset({FOLDER_COLLECTION, STORY_ARC_COLLECTION})
_SEARCH_ORDER_BY = "search_score"


def apply_collection_order_memory(
    params: MutableMapping, old_top_collection: str, new_top_collection: str
) -> None:
    """
    Carry the remembered sort across a top collection change.

    Files the sort the old collection is leaving with, then restores the sort
    the new collection was last browsed with. The browser store does this for
    collection switches the user makes; this covers the ones the server makes
    on its own when a url or a settings change forces a different top
    collection, which would otherwise leak one collection's sort into another.
    """
    if old_top_collection == new_top_collection:
        return
    memory = dict(params.get("collection_order_memory") or {})
    order_by = params.get("order_by")
    if old_top_collection and order_by and order_by != _SEARCH_ORDER_BY:
        memory[old_top_collection] = {
            "order_by": order_by,
            "order_reverse": bool(params.get("order_reverse")),
            "order_extra_keys": list(params.get("order_extra_keys") or ()),
        }
    params["collection_order_memory"] = memory

    remembered = memory.get(new_top_collection)
    if not remembered or params.get("search"):
        # An active search owns the sort until it's cleared.
        return
    params["order_by"] = remembered["order_by"]
    params["order_reverse"] = remembered["order_reverse"]
    params["order_extra_keys"] = list(remembered.get("order_extra_keys") or ())


class BrowserSettingsBaseView(SettingsBaseView):
    """Browser settings — model config, order-by default, and reset."""

    MODEL = SettingsBrowser
    CLIENT = ClientChoices.API
    FILTER_ARGS = BROWSER_FILTER_ARGS
    CREATE_ARGS = BROWSER_CREATE_ARGS

    def set_order_by_default(self, params: MutableMapping) -> None:
        """Set dynamic default for null order_by by collection."""
        if params["order_by"]:
            return
        collection = self.kwargs.get("collection")
        order_by = (
            "filename"
            if collection == FOLDER_COLLECTION
            else "story_arc_number"
            if collection == STORY_ARC_COLLECTION
            else "sort_name"
        )
        params["order_by"] = order_by

    def reset_browser_settings(self) -> dict:
        """Reset browser settings to the site defaults and return the params dict."""
        # ``_get_or_create_settings`` returns the broad ``SettingsBase``
        # supertype; ``self.MODEL`` (``SettingsBrowser``) determines the
        # concrete type.
        instance = cast(
            "SettingsBrowser",
            self._get_or_create_settings(
                self.MODEL,
                self.CLIENT,
                self.FILTER_ARGS,
                self.CREATE_ARGS,
            ),
        )
        defaults = self.get_browser_site_params()

        # Reset direct fields
        for key in SettingsBrowser.DIRECT_KEYS:
            setattr(instance, key, defaults[key])

        # Reset show FK to default show row
        self._save_browser_show(instance, defaults["show"])
        instance.save()

        # Reset filters in-place
        self._save_browser_filters(
            instance.filters,  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
            defaults["filters"],
        )

        # Reset last_route in-place
        self._save_browser_last_route(
            instance.last_route,  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
            defaults["last_route"],
        )

        return self.browser_instance_to_dict(instance)


class BrowserSettingsView(BrowserSettingsBaseView):
    """Browser settings GET/PATCH/DELETE endpoint."""

    input_serializer_class: type[SettingsInputSerializer] = (
        BrowserSettingsInputSerializer
    )
    serializer_class: type[BaseSerializer] | None = BrowserSettingsSerializer

    # ── Validation ──────────────────────────────────────────────────

    @staticmethod
    def _validate_browse_top_collection(
        params, collection: str, top_collection: str
    ) -> None:
        """Validate top collection for browse collections (collection vocabulary)."""
        show = params["show"]
        if collection == Collection.ROOT or (
            collection in COLLECTION_ORDER
            and show.get(top_collection)
            and COLLECTION_ORDER.index(top_collection)
            < COLLECTION_ORDER.index(collection)
        ):
            return

        for show_collection, on in show.items():
            if on:
                params["top_collection"] = show_collection
                break
        else:
            params["top_collection"] = Collection.COMIC

    @classmethod
    def _validate_top_collection(
        cls, params, collection: str, top_collection: str
    ) -> None:
        """Validate top collection."""
        if collection == top_collection:
            return

        if collection in _OWN_ROUTE_COLLECTIONS:
            params["top_collection"] = collection
        else:
            cls._validate_browse_top_collection(params, collection, top_collection)

    def _validate_settings_get(self, validated_data, params: dict) -> dict:
        """Validate and fix settings on GET."""
        # This is a micro version of browser/validate.py
        # It would be ideal to combine them but browser validate does redirects so maybe later.
        top_collection = params["top_collection"]
        collection = (
            validated_data.get("collection", Collection.ROOT)
            if validated_data
            else Collection.ROOT
        )
        self._validate_top_collection(params, collection, top_collection)
        apply_collection_order_memory(params, top_collection, params["top_collection"])
        self.set_order_by_default(params)
        return params

    # ── HTTP methods ────────────────────────────────────────────────

    @extend_schema(parameters=[BrowserSettingsInputSerializer])
    def get(self, *args, **kwargs) -> Response:
        """Get session settings."""
        serializer = self.input_serializer_class(data=self.request.GET)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data
        only = validated_data.get("only") if validated_data else None
        params = self.load_params_from_settings(only=only)
        params = self._validate_settings_get(validated_data, params)
        serializer = self.get_serializer(params)
        return Response(serializer.data)

    @extend_schema(responses=BrowserSettingsSerializer)
    def patch(self, *args, **kwargs) -> Response:
        """Update session settings."""
        data = self.request.data
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        updates = serializer.validated_data
        params = self.load_params_from_settings()
        params.update(updates)
        self.save_params_to_settings(params)
        serializer = self.get_serializer(params)
        return Response(serializer.data)

    @extend_schema(responses={200: BrowserSettingsSerializer})
    def delete(self, *args, **kwargs) -> Response:
        """Reset browser settings to the site defaults."""
        params = self.reset_browser_settings()
        self.set_order_by_default(params)
        serializer = self.get_serializer(params)
        return Response(serializer.data)
