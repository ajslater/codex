"""Reader settings views."""

from types import MappingProxyType
from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from codex.collection import Collection
from codex.models import Comic, Folder, Series
from codex.models.readinglist import ReadingList
from codex.models.settings import ClientChoices, SettingsReader
from codex.serializers.reader import (
    ReaderScopedSettingsSerializer,
    ReaderScopedUpdateSerializer,
    ReaderSettingsResetSerializer,
    ReaderSettingsSerializer,
)
from codex.settings.db import get_reader_defaults
from codex.views.read_state import OwnerFilterMixin
from codex.views.readinglists.access import to_pk
from codex.views.settings import NULL_VALUES, SettingsBaseView

# scope → (SettingsReader FK field, Comic FK for auto-resolve, Model for name).
# Collection vocabulary now: "global" (reader-only, no FK), "comics" = per-comic.
# publishers/imprints/series/volumes all resolve to the series scope;
# "folders" and "arcs" are their own scopes.
_GLOBAL_SCOPE = "global"
_COMIC_SCOPE = Collection.COMIC
# Series-aliased scopes collapse to the canonical "series" scope in responses.
_SERIES_ALIAS_SCOPES = frozenset(
    {Collection.PUBLISHER, Collection.IMPRINT, Collection.VOLUME}
)
_SCOPE_MAP = MappingProxyType(
    {
        _GLOBAL_SCOPE: (None, None, None),
        _COMIC_SCOPE: ("comic_id", None, None),
        Collection.PUBLISHER: ("series_id", "series_id", Series),
        Collection.IMPRINT: ("series_id", "series_id", Series),
        Collection.SERIES: ("series_id", "series_id", Series),
        Collection.VOLUME: ("series_id", "series_id", Series),
        Collection.FOLDER: ("folder_id", "parent_folder_id", Folder),
        Collection.ARC: ("reading_list_id", None, ReadingList),
    }
)
# Map comic_fk → (related_attr_on_comic, field_to_read_for_name).
# The reader settings GET prefetches the comic with these joined so
# the per-scope display name comes off the prefetched comic instead
# of firing a fresh ``Model.objects.filter(pk).values_list("name")``
# query (sub-plan 02 #1 / Tier 2 #7). Reading-list scope's pk comes
# from a query param, not from the comic, so it falls back to a
# separate lookup when requested.
_COMIC_FK_TO_RELATED: MappingProxyType[str, tuple[str, str]] = MappingProxyType(
    {
        "series_id": ("series", "name"),
        "parent_folder_id": ("parent_folder", "name"),
    }
)


class ReaderSettingsBaseView(OwnerFilterMixin, SettingsBaseView):
    """Reader settings — model config, defaults, reset, and scope lookups."""

    MODEL = SettingsReader
    CLIENT = ClientChoices.API
    FILTER_ARGS = MappingProxyType(
        {
            "comic__isnull": True,
            "series__isnull": True,
            "folder__isnull": True,
            "reading_list__isnull": True,
        }
    )
    CREATE_ARGS = MappingProxyType(
        {"comic": None, "series": None, "folder": None, "reading_list": None}
    )

    # ── Defaults & reset ────────────────────────────────────────────

    @staticmethod
    def reset_reader_settings(instance: SettingsReader) -> dict:
        """Reset global reader settings to the site defaults."""
        defaults = get_reader_defaults()
        for key, value in defaults.items():
            setattr(instance, key, value)
        instance.save()
        return defaults

    # ── Auth + scope lookups ────────────────────────────────────────
    # (inlined from the former _ReaderSettingsAuthMixin / OwnerFilterMixin)

    def _get_settings_lookup(self, **extra):
        """Build the base lookup for a SettingsReader query."""
        # ``get_owner_filter`` from OwnerFilterMixin returns the
        # same {"user_id"|"session_id": ...} shape; consolidating here
        # closes the duplicated copy that used to live on this class
        # (sub-plan 02 #5 / Tier 4 #12).
        auth_filter = self.get_owner_filter()
        return {"client": ClientChoices.API, **auth_filter, **extra}

    @staticmethod
    def _instance_to_dict(instance: SettingsReader | None) -> dict | None:
        """Convert a SettingsReader to a settings dict, or None."""
        if instance is None:
            return None
        return {key: getattr(instance, key) for key in instance.DIRECT_KEYS}

    def _get_global_settings(self) -> SettingsReader:
        """Get or create the global reader settings row."""
        # ``get_or_create`` is the atomic primitive — single query on
        # the hit path, two on the create path with race-condition
        # awareness. Replaces the manual ``filter().first() + create()``
        # pattern (sub-plan 02 #2). FILTER_ARGS scope the lookup to the
        # null-FK row; CREATE_ARGS get supplied as ``defaults`` along
        # with the site reader defaults so a freshly created global row is
        # canonical — its stored values match what the user sees.
        base_lookup = self._get_settings_lookup()
        filter_kwargs = {**base_lookup, **self.FILTER_ARGS}
        instance, _ = SettingsReader.objects.get_or_create(
            defaults={**base_lookup, **self.CREATE_ARGS, **get_reader_defaults()},
            **filter_kwargs,
        )
        return instance

    def _get_scoped_settings(self, scope_fk_field: str, scope_pk: int):
        """Get a scoped SettingsReader row or None."""
        lookup = self._get_settings_lookup(**{scope_fk_field: scope_pk})
        return SettingsReader.objects.filter(**lookup).first()

    def _get_or_create_scoped_settings(
        self, scope_fk_field: str, scope_pk: int
    ) -> SettingsReader:
        """Get or create a scoped SettingsReader row."""
        lookup = self._get_settings_lookup(**{scope_fk_field: scope_pk})
        instance, _ = SettingsReader.objects.get_or_create(defaults={}, **lookup)
        return instance


class ReaderSettingsView(ReaderSettingsBaseView):
    """
    Consolidated reader settings endpoint.

    Mounted at both ``c/settings`` (no comic context) and
    ``c/<int:pk>/settings`` (comic context available).

    GET — request one or more scopes via ``?scopes=global,series,comics``.
          When *pk* is in the URL the view can auto-resolve
          intermediate scope pks from the comic.
          ``?reading_list_pk=<id>`` is required for the ``arcs`` scope.

    PATCH — send ``scope`` (global/comics/series/folders/arcs) and, for
            every scope except ``global``, ``scope_pk`` together with the
            settings fields to update.
    """

    serializer_class: type[BaseSerializer] | None = ReaderScopedUpdateSerializer

    # ── GET helpers ─────────────────────────────────────────────────

    def _resolve_scope_pk(
        self,
        scope: str,
        comic_fk: str | None,
        comic: Comic | None,
    ) -> int | None:
        """Return the scope pk for an intermediate scope, or None."""
        if scope == Collection.ARC:
            raw = self.request.GET.get("reading_list_pk")
            return to_pk(raw, "reading_list_pk") if raw else None
        if comic and comic_fk:
            return getattr(comic, comic_fk, None)
        return None

    def _check_scope_target(self, scope: str, scope_pk: int) -> None:
        """
        Refuse settings for anything the user may not see, or that is not there.

        A list another user owns is indistinguishable from a missing one.
        """
        model = Comic if scope == _COMIC_SCOPE else _SCOPE_MAP[scope][2]
        if model is None:
            return
        user = self.request.user
        if model is ReadingList:
            visible = self.reading_list_visibility_filter(user)
        else:
            # The reader stays open on a stamped comic (D8); so do its settings.
            visible = self.get_acl_filter(model, user, include_missing=True)
        if not model.objects.filter(visible, pk=scope_pk).exists():
            reason = f"{scope} {scope_pk} not found"
            raise NotFound(detail=reason)

    @staticmethod
    def _canonical_scope(scope: str) -> str:
        """Normalise arc-collection aliases (publishers/imprints/volumes) → series."""
        if scope in _SERIES_ALIAS_SCOPES:
            return Collection.SERIES
        return scope

    def _resolve_scope_name(
        self,
        scope_pk: int,
        comic_fk: str | None,
        comic: Comic | None,
        model,
    ) -> str:
        """
        Resolve the display name for a non-global, non-comic scope.

        For series / folder scopes the name comes off the prefetched
        comic's joined related row (sub-plan 02 #1 / Tier 2 #7) — no
        extra query. For a reading list the scope_pk comes from a query
        param so the comic prefetch can't help; fall back to a
        targeted lookup.
        """
        if comic_fk and comic is not None:
            related = _COMIC_FK_TO_RELATED.get(comic_fk)
            if related:
                related_attr, name_field = related
                related_obj = getattr(comic, related_attr, None)
                if related_obj is not None:
                    return getattr(related_obj, name_field, "") or ""
        if not model:
            return ""
        # The ``?reading_list_pk=`` fallback is a third path with its own
        # caller-supplied pk, so it needs its own gate; the comic
        # prefetch cannot cover it.
        acl_filter = self.get_acl_filter(model, self.request.user, include_missing=True)
        return (
            model.objects.filter(acl_filter, pk=scope_pk)
            .values_list("name", flat=True)
            .first()
            or ""
        )

    def _get_scope(self, scope, scopes_out, comic, scope_info) -> None:
        config = _SCOPE_MAP.get(scope)
        if config is None:
            return
        fk_field, comic_fk, model = config
        canon = self._canonical_scope(scope)

        if scope == _GLOBAL_SCOPE:
            instance = self._get_global_settings()
            scopes_out[canon] = self._instance_to_dict(instance)

        elif scope == _COMIC_SCOPE:
            if comic:
                instance = self._get_scoped_settings("comic_id", comic.pk)
                scopes_out[canon] = self._instance_to_dict(instance)

        else:
            scope_pk = self._resolve_scope_pk(scope, comic_fk, comic)
            if scope_pk and fk_field:
                instance = self._get_scoped_settings(fk_field, scope_pk)
                scopes_out[canon] = self._instance_to_dict(instance)
                name = self._resolve_scope_name(scope_pk, comic_fk, comic, model)
                scope_info[canon] = {"pk": scope_pk, "name": name}

    @staticmethod
    def _needed_comic_fks(requested: list[str]) -> set[str]:
        """Collect the comic FKs the requested scopes resolve through."""
        configs = (_SCOPE_MAP.get(scope) for scope in requested)
        return {config[1] for config in configs if config and config[1]}

    def _prefetch_comic(self, requested: list[str], comic_pk: int | None):
        """
        Fetch the comic once if any non-global, non-comic scope needs it.

        ``select_related`` joins the related rows so the per-scope
        display name comes off this one comic instead of firing a
        separate ``Model.objects.filter(pk)`` query per scope
        (sub-plan 02 #1 / Tier 2 #7).
        """
        needed_comic_fks = self._needed_comic_fks(requested)
        if not needed_comic_fks or not comic_pk:
            return None
        select_related = [
            _COMIC_FK_TO_RELATED[fk][0]
            for fk in needed_comic_fks
            if fk in _COMIC_FK_TO_RELATED
        ]
        # This endpoint resolved container names for any comic pk a
        # caller supplied. ``_resolve_scope_name`` reads the folder
        # and series names off forward FK descriptors, which resolve
        # through ``_base_manager`` and cannot be filtered by any Q,
        # so gating the comic fetch is what closes that path too.
        # ``include_missing``: the reader stays open on a stamped
        # comic (D8), and its settings must follow it.
        acl_filter = self.get_acl_filter(Comic, self.request.user, include_missing=True)
        qs = Comic.objects.filter(acl_filter).only(*needed_comic_fks)
        if select_related:
            qs = qs.select_related(*select_related)
        try:
            comic = qs.get(pk=comic_pk)
        except Comic.DoesNotExist as exc:
            reason = f"comic {comic_pk} not found"
            raise NotFound(detail=reason) from exc
        else:
            return comic

    # ── HTTP methods ────────────────────────────────────────────────

    @extend_schema(responses=ReaderScopedSettingsSerializer)
    def get(self, *args, **kwargs) -> Response:
        """Return settings for one or more scopes."""
        scopes_str = self.request.GET.get("scopes", _GLOBAL_SCOPE)
        requested = scopes_str.split(",")
        comic_pk: int | None = self.kwargs.get("pk")
        comic: Comic | None = self._prefetch_comic(requested, comic_pk)

        scopes_out: dict = {}
        scope_info: dict = {}

        for scope in requested:
            self._get_scope(scope, scopes_out, comic, scope_info)

        data = {"scopes": scopes_out, "scope_info": scope_info}
        return Response(data)

    @extend_schema(
        request=ReaderScopedUpdateSerializer,
        responses=ReaderSettingsSerializer,
    )
    def patch(self, *args, **kwargs) -> Response:
        """Update settings for a single scope."""
        serializer = self.get_serializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        scope = data.pop("scope")
        scope_pk = data.pop("scope_pk", None)

        config = _SCOPE_MAP.get(scope)
        if config is None:
            raise ValidationError({"scope": f"Invalid scope: {scope}"})

        if scope == _GLOBAL_SCOPE:
            # Reject null/blank updates for global to preserve defaults.
            data = {k: v for k, v in data.items() if v not in NULL_VALUES}
            instance = self._get_global_settings()
        else:
            if not scope_pk:
                raise ValidationError(
                    {"scope_pk": "scope_pk is required for non-global scopes."}
                )
            # Non-global ``_SCOPE_MAP`` entries always have a string
            # FK name and the guard above proved ``scope_pk`` is set;
            # narrow both for the type checker.
            fk_field = cast("str", config[0])
            self._check_scope_target(scope, scope_pk)
            instance = self._get_or_create_scoped_settings(fk_field, scope_pk)

        for key, value in data.items():
            if key in instance.DIRECT_KEYS:
                setattr(instance, key, value)
        instance.save()

        result = self._instance_to_dict(instance)
        output_serializer = ReaderSettingsSerializer(result)
        return Response(output_serializer.data)

    @extend_schema(
        request=ReaderScopedUpdateSerializer,
        responses={200: ReaderSettingsResetSerializer},
    )
    def delete(self, *args, **kwargs) -> Response:
        """Reset settings for a single scope to model defaults."""
        serializer = self.get_serializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        scope = data.get("scope", _GLOBAL_SCOPE)
        scope_pk = data.get("scope_pk")

        config = _SCOPE_MAP.get(scope)
        if config is None:
            raise ValidationError({"scope": f"Invalid scope: {scope}"})

        if scope == _GLOBAL_SCOPE:
            # Global scope: reset to model defaults (can't delete).
            instance = self._get_global_settings()
            result = self.reset_reader_settings(instance)
        else:
            if not scope_pk:
                raise ValidationError(
                    {"scope_pk": "scope_pk is required for non-global scopes."}
                )
            # Same narrowing as the update path above.
            fk_field = cast("str", config[0])
            # Delete the scoped row entirely — absence means "inherit".
            lookup = self._get_settings_lookup(**{fk_field: scope_pk})
            SettingsReader.objects.filter(**lookup).delete()
            result = None

        output_serializer = ReaderSettingsResetSerializer(result)
        return Response(output_serializer.data)
