"""Saved browser settings views."""

from types import MappingProxyType

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from loguru import logger
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from codex.models.age_rating import AgeRating, AgeRatingMetron
from codex.models.identifier import IdentifierSource
from codex.models.named import (
    Character,
    Country,
    CreditPerson,
    Genre,
    Language,
    Location,
    OriginalFormat,
    Reprint,
    SeriesGroup,
    Story,
    Tag,
    Tagger,
    Team,
    Universe,
)
from codex.models.readinglist import ReadingList
from codex.models.settings import (
    ClientChoices,
    SettingsBrowser,
    SettingsBrowserFilters,
    SettingsBrowserLastRoute,
)
from codex.serializers.browser.saved import (
    SavedBrowserSettingsListSerializer,
    SavedBrowserSettingsSaveSerializer,
    SavedSettingNameSerializer,
    SavedSettingsLoadSerializer,
    SavedSettingsUpdateSerializer,
)
from codex.views.auth import AuthFilterGenericAPIView
from codex.views.readinglists.access import visible_lists
from codex.views.settings import (
    BROWSER_CREATE_ARGS,
    BROWSER_FILTER_ARGS,
    SETTINGS_BROWSER_SELECT_RELATED,
    SettingsBaseView,
)

# Map filter field names to the model whose PKs they store. Most are
# NamedModels; ``Reprint`` is not, so the validator only leans on the pk.
_FILTER_FK_MODEL_MAP = MappingProxyType(
    {
        "age_rating_metron": AgeRatingMetron,
        "age_rating_tagged": AgeRating,
        "characters": Character,
        "country": Country,
        "credits": CreditPerson,
        "genres": Genre,
        "identifier_source": IdentifierSource,
        "language": Language,
        "locations": Location,
        "original_format": OriginalFormat,
        "reprints": Reprint,
        "series_groups": SeriesGroup,
        "reading_lists": ReadingList,
        "stories": Story,
        "tagger": Tagger,
        "tags": Tag,
        "teams": Team,
        "universes": Universe,
    }
)


def _validate_filter_field(
    filters_data: dict, field: str, model_qs: QuerySet, warnings: list[str]
):
    """Validate one filter field against the rows it may name."""
    pk_list = filters_data.get(field)
    if not pk_list or not isinstance(pk_list, list):
        return
    # Skip null sentinel values
    real_pks = frozenset({pk for pk in pk_list if pk is not None})
    if not real_pks:
        return
    existing_pks = frozenset(
        model_qs.filter(pk__in=real_pks).values_list("pk", flat=True)
    )
    if bad_pks := frozenset(real_pks - existing_pks):
        logger.info(
            f"Saved settings filter {field!r}: removing invalid PK(s): {sorted(bad_pks)}"
        )
        # Keep None sentinels plus valid PKs, in their stored order. A list,
        # because the caller writes this back to a JSON column.
        cleaned = [pk for pk in pk_list if pk not in bad_pks]
        filters_data[field] = cleaned
        warnings.append(field)


def _validate_filter_pks(
    filters_data: dict,
    filters_obj: SettingsBrowserFilters | None = None,
    user=None,
) -> list[str]:
    """
    Validate FK-based filter PKs and strip invalid ones.

    Modifies *filters_data* in place.  When *filters_obj* is provided the
    cleaned values are persisted back to the database so subsequent loads
    skip the validation. A list pk is valid only when *user* may see the
    list; anyone else's personal list is stripped like a missing one.

    Returns a list of filter field names that had invalid PKs removed.
    """
    warnings: list[str] = []
    for field, model in _FILTER_FK_MODEL_MAP.items():
        model_qs = model.objects.all()
        if model is ReadingList:
            # Another user's personal list is no list at all.
            model_qs = visible_lists(user)
        _validate_filter_field(filters_data, field, model_qs, warnings)
    # Persist the cleaned filters back to the row.
    if warnings and filters_obj is not None:
        for field in warnings:
            setattr(filters_obj, field, filters_data[field])
        filters_obj.save()

    return warnings


class _SavedSettingsOwnerMixin:
    """Shared user/session resolution for saved-settings views."""

    def _get_user_and_session(self):
        user = self.request.user  # pyright: ignore [reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        if user and getattr(user, "pk", None):
            return user, None
        if not self.request.session.session_key:  # pyright: ignore [reportAttributeAccessIssue], # ty: ignore[missing-attribute]
            self.request.session.save()  # pyright: ignore [reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        return None, self.request.session.session_key  # pyright: ignore [reportAttributeAccessIssue], # ty: ignore[missing-attribute]

    def _owner_kwargs(self):
        user, session_key = self._get_user_and_session()
        if user:
            return {"user": user}
        return {"session_id": session_key}


class SavedBrowserSettingsListView(_SavedSettingsOwnerMixin, AuthFilterGenericAPIView):
    """GET: list saved settings.  POST: save current settings with a name."""

    serializer_class: type[BaseSerializer] | None = SavedBrowserSettingsListSerializer

    def get(self, *args, **kwargs) -> Response:
        """Return list of saved setting names."""
        owner = self._owner_kwargs()
        qs = (
            SettingsBrowser.objects.filter(client=ClientChoices.API, **owner)
            .exclude(name="")
            .order_by("name")
            .values("pk", "name", "opds_start")
        )
        serializer = self.get_serializer({"savedSettings": list(qs)})
        return Response(serializer.data)

    @staticmethod
    def _copy_settings(source: SettingsBrowser, target: SettingsBrowser):
        """Copy all settings columns from source to target."""
        for key in SettingsBrowser.DIRECT_KEYS:
            setattr(target, key, getattr(source, key))
        target.search = source.search
        target.show = source.show
        target.save()

        # Copy filters
        src_filters = source.filters  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        tgt_filters = target.filters  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        for key in SettingsBrowserFilters.FILTER_KEYS:
            setattr(tgt_filters, key, getattr(src_filters, key))
        tgt_filters.save()

        # Copy last_route
        src_route = source.last_route  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        tgt_route = target.last_route  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        tgt_route.collection = src_route.collection
        tgt_route.pks = src_route.pks
        tgt_route.page = src_route.page
        tgt_route.save()

    @extend_schema(
        request=SavedBrowserSettingsSaveSerializer,
        responses={
            200: SavedBrowserSettingsSaveSerializer,
            201: SavedBrowserSettingsSaveSerializer,
        },
    )
    def post(self, *args, **kwargs) -> Response:
        """Save current settings with a name.  Overwrites if name exists."""
        serializer = SavedBrowserSettingsSaveSerializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]

        user, session_key = self._get_user_and_session()
        owner = {"user": user} if user else {"session_id": session_key}

        # Find the current (unnamed) settings row.
        current = (
            SettingsBrowser.objects.filter(client=ClientChoices.API, name="", **owner)
            .select_related(*SETTINGS_BROWSER_SELECT_RELATED)
            .first()
        )
        if not current:
            return Response({"detail": "No current settings found."}, status=404)

        # Check for existing saved setting with the same name.
        existing = (
            SettingsBrowser.objects.filter(client=ClientChoices.API, name=name, **owner)
            .select_related(*SETTINGS_BROWSER_SELECT_RELATED)
            .first()
        )
        if existing:
            self._copy_settings(current, existing)
            created = False
        else:
            # Create new named setting by cloning the current row.
            # Mirror ``_copy_settings`` and pull every column from
            # ``DIRECT_KEYS`` rather than enumerating fields by hand —
            # the latter silently drops new columns (``view_mode``,
            # ``table_columns``, ``table_cover_size``,
            # ``order_extra_keys``, …) until someone remembers to
            # update both sites.
            direct_kwargs = {
                key: getattr(current, key) for key in SettingsBrowser.DIRECT_KEYS
            }
            new_sb = SettingsBrowser.objects.create(
                user=user,
                session_id=session_key,
                client=ClientChoices.API,
                name=name,
                show=current.show,
                **direct_kwargs,
            )
            # Clone filters
            src_filters = current.filters
            new_filters = SettingsBrowserFilters(browser=new_sb)
            for key in SettingsBrowserFilters.FILTER_KEYS:
                val = getattr(src_filters, key)
                if isinstance(val, list):
                    val = list(val)
                setattr(new_filters, key, val)
            new_filters.save()

            # Clone last_route
            src_route = current.last_route
            SettingsBrowserLastRoute.objects.create(
                browser=new_sb,
                collection=src_route.collection,
                pks=list(src_route.pks) if src_route.pks else [0],
                page=src_route.page,
            )
            created = True

        return Response(
            {"name": name, "created": created},
            status=201 if created else 200,
        )


class SavedBrowserSettingsLoadView(SettingsBaseView):
    """GET: load a saved setting by pk.  PATCH: its options.  DELETE: delete it."""

    MODEL = SettingsBrowser
    CLIENT = ClientChoices.API
    FILTER_ARGS = BROWSER_FILTER_ARGS
    CREATE_ARGS = BROWSER_CREATE_ARGS

    serializer_class: type[BaseSerializer] | None = SavedSettingsLoadSerializer

    def _owner_kwargs(self):
        user = self._get_request_user()
        session_key = self._ensure_session_key()
        if user:
            return {"user": user}
        return {"session_id": session_key}

    def get(self, *args, **kwargs) -> Response:
        """Load saved settings by pk and validate filter PKs."""
        pk = self.kwargs["pk"]
        owner = self._owner_kwargs()

        saved = (
            SettingsBrowser.objects.filter(pk=pk, client=ClientChoices.API, **owner)
            .exclude(name="")
            .select_related(*SETTINGS_BROWSER_SELECT_RELATED)
            .first()
        )
        if not saved:
            return Response({"detail": "Saved setting not found."}, status=404)

        # Build the settings dict.
        data = self.browser_instance_to_dict(saved)

        # Validate filter PKs, persist cleaned data, and collect warnings.
        filters_obj = saved.filters
        filter_warnings = _validate_filter_pks(
            data.get("filters", {}), filters_obj, owner.get("user")
        )

        result = {
            "settings": data,
            "filterWarnings": filter_warnings,
        }
        serializer = self.get_serializer(result)
        return Response(serializer.data)

    @extend_schema(
        request=SavedSettingsUpdateSerializer, responses=SavedSettingNameSerializer
    )
    def patch(self, *args, **kwargs) -> Response:
        """
        Place a saved setting on the OPDS start pages, or take it off.

        Only a signed-in user's own views: OPDS clients never share an
        anonymous session, so a session's views could never appear there.
        """
        serializer = SavedSettingsUpdateSerializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        saved = None
        if user := self._get_request_user():
            saved = (
                SettingsBrowser.objects.filter(
                    pk=self.kwargs["pk"], client=ClientChoices.API, user=user
                )
                .exclude(name="")
                .first()
            )
        if not saved:
            return Response({"detail": "Saved setting not found."}, status=404)

        saved.opds_start = serializer.validated_data["opds_start"]
        # ``save`` rather than a queryset ``update`` so ``updated_at`` moves.
        saved.save(update_fields=("opds_start", "updated_at"))
        item = {"pk": saved.pk, "name": saved.name, "opds_start": saved.opds_start}
        return Response(SavedSettingNameSerializer(item).data)

    def delete(self, *args, **kwargs) -> Response:
        """Delete saved settings by pk."""
        pk = self.kwargs["pk"]
        owner = self._owner_kwargs()

        deleted_count, _ = (
            SettingsBrowser.objects.filter(pk=pk, client=ClientChoices.API, **owner)
            .exclude(name="")
            .delete()
        )

        if not deleted_count:
            return Response({"detail": "Saved setting not found."}, status=404)
        return Response(status=204)
