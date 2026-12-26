"""Base class for settings."""

from abc import ABC
from collections.abc import Mapping, Sequence
from copy import deepcopy
from decimal import Decimal
from types import MappingProxyType
from typing import cast

from django.contrib.auth.models import AbstractBaseUser, AnonymousUser
from django.db import IntegrityError, transaction
from loguru import logger

from codex.choices.browser import admin_default_route_for, coherent_top_collection
from codex.collection import Collection
from codex.models.settings import (
    MAX_SEARCH_LEN,
    ClientChoices,
    SettingsBase,
    SettingsBrowser,
    SettingsBrowserFilters,
    SettingsBrowserLastRoute,
    SettingsBrowserShow,
    SettingsReader,
)
from codex.settings.db import folder_view_on, get_browser_defaults, get_reader_defaults
from codex.views.auth import AuthFilterGenericAPIView

CREDIT_PERSON_UI_FIELD = "credits"
STORY_ARC_UI_FIELD = "story_arcs"
IDENTIFIER_TYPE_UI_FIELD = "identifier_source"
SETTINGS_BROWSER_SELECT_RELATED = ("show", "filters", "last_route")

BROWSER_FILTER_ARGS = MappingProxyType({"name": ""})
BROWSER_CREATE_ARGS = MappingProxyType({"name": ""})
NULL_VALUES: frozenset = frozenset({"", None})
_SHOW_KEYS = (
    Collection.PUBLISHER,
    Collection.IMPRINT,
    Collection.SERIES,
    Collection.VOLUME,
)
# Site default keys seeded onto a new API browser row. ``table_columns`` is
# deliberately absent: it is never seeded, the SPA falls back to the site
# default per collection at read time.
_SEEDED_BROWSER_KEYS = (
    "top_collection",
    "order_by",
    "order_reverse",
    "view_mode",
    "twenty_four_hour_time",
    "always_show_filename",
)


# Filters that hold one value, not a list of pks.
_SCALAR_FILTER_KEYS = frozenset({"read_state"})


def _stored_filter_value(value):
    """
    Return a filter list item as its JSON column stores it.

    The community rating filter validates to ``Decimal``, which the JSON
    encoder can't write. Its exact string goes in instead: the comic query,
    the serializers' ``to_representation`` and the change check below all
    take it as it reads back, so no decoder is needed.
    """
    return str(value) if isinstance(value, Decimal) else value


class SettingsBaseView(AuthFilterGenericAPIView, ABC):
    """
    Core settings model access with full read/write support.

    Provides the low-level read/write interface to the settings database
    models.  Subclasses must set MODEL, CLIENT, FILTER_ARGS, and
    CREATE_ARGS.
    """

    # Must override these in concrete subclasses.
    MODEL: type[SettingsReader | SettingsBrowser]
    CLIENT: ClientChoices
    FILTER_ARGS: Mapping = MappingProxyType({})
    CREATE_ARGS: Mapping = MappingProxyType({})

    # Browser settings config for cross-reading (e.g. get_last_route from
    # a reader view).  Defaults to API browser settings; OPDS views
    # override BROWSER_CLIENT.
    BROWSER_MODEL: type[SettingsBrowser] = SettingsBrowser
    BROWSER_CLIENT: ClientChoices = ClientChoices.API

    def __init__(self, *args, **kwargs) -> None:
        """Init the per-request settings-row memo."""
        super().__init__(*args, **kwargs)
        # (model, client) → settings instance. Views are instantiated per
        # request, so this caches the row for the request only — dropping
        # the second fetch (and its uncachable django_session probe) that
        # the load-then-save pattern used to pay on every browse GET.
        self._settings_instances: dict = {}

    # ── Session / user helpers ──────────────────────────────────────

    def _get_request_user(self):
        """Return the authenticated user or None."""
        user = self.request.user
        if user and getattr(user, "pk", None):
            return user
        return None

    # ── Model field introspection ───────────────────────────────────

    @staticmethod
    def _get_field_default(model, field_name):
        """Get the default value for a model field, calling it if callable."""
        default = model._meta.get_field(field_name).default
        return default() if callable(default) else default

    # ── Settings row CRUD ───────────────────────────────────────────

    @staticmethod
    def _get_or_create_settings_user(
        model: type[SettingsReader | SettingsBrowser],
        user: AbstractBaseUser | AnonymousUser,
        session_key: str | None,
        base_filter: Mapping,
        only: Sequence[str] | None,
    ) -> SettingsBrowser | SettingsReader | None:
        instance = model.objects.filter(user=user, **base_filter)
        if model is SettingsBrowser:
            instance = instance.select_related(*SETTINGS_BROWSER_SELECT_RELATED)
        if only:
            instance = instance.only(*only)
        instance = instance.first()
        if instance is None:
            return None

        if session_key and instance.session_id != session_key:
            # Discard any anonymous row that owns the new session so
            # the unique constraint isn't violated.
            model.objects.filter(
                session_id=session_key, user__isnull=True, **base_filter
            ).delete()
            instance.session_id = session_key
            instance.save(update_fields=("session_id", "updated_at"))
        return instance

    @staticmethod
    def _get_or_create_settings_session(
        model: type[SettingsReader | SettingsBrowser],
        user: AbstractBaseUser | AnonymousUser | None,
        session_key: str,
        base_filter: Mapping,
        only: Sequence[str] | None,
    ):
        instance = model.objects.filter(session_id=session_key, **base_filter)
        if model is SettingsBrowser:
            instance = instance.select_related(*SETTINGS_BROWSER_SELECT_RELATED)
        elif only:
            instance = instance.only(*only)
        instance = instance.first()
        if instance is None:
            return None

        if user and instance.user_id is None:
            # Promote anonymous row to a user row (first login).
            instance.user = user
            instance.save(update_fields=("user_id", "updated_at"))
        return instance

    @staticmethod
    def _get_admin_default_route() -> Mapping:
        """Translate the site default top collection into a redirect target."""
        return admin_default_route_for(get_browser_defaults()["top_collection"])

    @classmethod
    def _get_factory_show(cls) -> dict:
        """Return the model-default show flags."""
        return {k: cls._get_field_default(SettingsBrowserShow, k) for k in _SHOW_KEYS}

    @classmethod
    def _browser_seed(cls, client, create_args) -> tuple[dict, dict, str, dict]:
        """
        Return the create kwargs, show flags, read state and last route to seed.

        API rows take every site default except ``table_columns``. OPDS rows
        stay on the factory defaults except ``top_collection``, made coherent
        with the factory show flags they get.
        """
        defaults = get_browser_defaults()
        create_kwargs = dict(create_args)
        if client == ClientChoices.OPDS:
            show = cls._get_factory_show()
            top_collection = coherent_top_collection(
                defaults["top_collection"], show, folder_view=folder_view_on()
            )
            create_kwargs.setdefault("top_collection", top_collection)
            return create_kwargs, show, "", {}
        for key in _SEEDED_BROWSER_KEYS:
            create_kwargs.setdefault(key, defaults[key])
        route = admin_default_route_for(create_kwargs["top_collection"])
        route["pks"] = list(route["pks"])
        return create_kwargs, defaults["show"], defaults["read_state"], route

    @classmethod
    def _create_browser_settings(cls, user, session_key, client, create_args):
        """
        Create a SettingsBrowser with its related show/filters/last_route.

        Seeds the row from the site defaults unless the caller already
        supplied a value. The seed applies only on row creation;
        ``_get_or_create_settings`` returns existing rows before reaching
        this branch, so a returning user's settings are never overwritten.

        The three rows go in as one unit, so a concurrent request never finds
        a browser row without its filters or last route, and an insert that
        loses a create race (``IntegrityError``) leaves nothing behind.
        """
        create_kwargs, show_flags, read_state, route = cls._browser_seed(
            client, create_args
        )
        show, _ = SettingsBrowserShow.objects.get_or_create(**show_flags)
        with transaction.atomic():
            instance = SettingsBrowser.objects.create(
                user=user,
                session_id=session_key,
                client=client,
                show=show,
                **create_kwargs,
            )
            SettingsBrowserFilters.objects.create(
                browser=instance, read_state=read_state
            )
            SettingsBrowserLastRoute.objects.create(browser=instance, **route)
        # Re-fetch with select_related so the reverse OneToOne accessors work.
        return SettingsBrowser.objects.select_related(
            *SETTINGS_BROWSER_SELECT_RELATED
        ).get(pk=instance.pk)

    @staticmethod
    def _create_reader_settings(user, session_key, client, filter_args, create_args):
        """
        Get or create the reader row, seeded with the site reader defaults.

        Keyed on the owner only, like ``_get_global_settings``: a lookup
        that also carried ``session_id`` would miss a user's global row and
        raise on ``unique_settingsreader_user_global``. ``get_or_create``
        also absorbs the race with a concurrent global-row create.
        """
        owner = {"user": user} if user else {"session_id": session_key}
        lookup = {"client": client, **filter_args, **owner}
        defaults = {
            **({"session_id": session_key} if user else {}),
            **create_args,
            **get_reader_defaults(),
        }
        instance, _ = SettingsReader.objects.get_or_create(defaults=defaults, **lookup)
        return instance

    @classmethod
    def _find_settings(
        cls,
        model: type[SettingsReader | SettingsBrowser],
        user: AbstractBaseUser | AnonymousUser | None,
        session_key: str | None,
        base_filter: Mapping,
        only: Sequence[str] | None,
    ) -> SettingsBrowser | SettingsReader | None:
        """Return the user's row, else the session's row, else None."""
        instance = None
        if user:
            instance = cls._get_or_create_settings_user(
                model, user, session_key, base_filter, only
            )
        if instance is None and session_key:
            instance = cls._get_or_create_settings_session(
                model, user, session_key, base_filter, only
            )
        return instance

    @classmethod
    def _create_settings(
        cls,
        model: type[SettingsReader | SettingsBrowser],
        user: AbstractBaseUser | AnonymousUser | None,
        session_key: str | None,
        client: ClientChoices,
        filter_args: Mapping,
        create_args: Mapping,
    ) -> SettingsBrowser | SettingsReader:
        if model is SettingsBrowser:
            return cls._create_browser_settings(user, session_key, client, create_args)
        return cls._create_reader_settings(
            user, session_key, client, filter_args, create_args
        )

    def _get_or_create_settings(
        self,
        model: type[SettingsReader | SettingsBrowser],
        client: ClientChoices,
        filter_args: Mapping,
        create_args: Mapping,
        only: Sequence[str] | None = None,
    ) -> SettingsBase:
        """
        Look up (or create) the settings row for the current user / session.

        Priority: authenticated user row > session row > create new.
        Handles login transitions (promoting anonymous session rows to user
        rows) and keeps the session FK current.
        """
        memo_key = (model, client)
        if (memoized := self._settings_instances.get(memo_key)) is not None:
            # A full row fetched earlier this request satisfies any
            # ``only`` subset too.
            return memoized

        user = self._get_request_user()
        session_key = self._ensure_session_key()

        base_filter = {"client": client, **filter_args}

        # 1. Authenticated user row, then 2. session row.
        instance = self._find_settings(model, user, session_key, base_filter, only)

        # 3. Nothing found — create.
        if instance is None:
            try:
                instance = self._create_settings(
                    model, user, session_key, client, filter_args, create_args
                )
            except IntegrityError:
                # A concurrent first request for this user or session, most
                # often a new visitor's page load and its API calls, created
                # the row after the lookups above. Use that row; with none,
                # the error was something else.
                instance = self._find_settings(
                    model, user, session_key, base_filter, only
                )
                if instance is None:
                    raise

        if only is None:
            # Only memoize full rows: an ``only()``-deferred instance
            # would lazy-load fields one query at a time if reused.
            self._settings_instances[memo_key] = instance
        return instance

    # ── Instance → dict conversion ──────────────────────────────────

    @staticmethod
    def browser_instance_to_dict(instance: SettingsBrowser) -> dict:
        """
        Convert a SettingsBrowser instance to the params dict.

        The serializer handles the q↔search translation on output; here
        we build the dict that the rest of the view layer consumes.
        """
        result: dict = {}
        for key in instance.DIRECT_KEYS:
            result[key] = getattr(instance, key)
        if len(result["search"]) > MAX_SEARCH_LEN:
            # SQLite ignores the column's width. A row older than the limit on
            # requests, or restored from a backup, can hold a search too long
            # to parse, so it is no search.
            result["search"] = ""

        # Show — from the related SettingsBrowserShow row.
        show_obj = instance.show
        result["show"] = {k: getattr(show_obj, k) for k in _SHOW_KEYS}

        # Filters — from the related SettingsBrowserFilters row.
        filters_obj = instance.filters  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        result["filters"] = {
            k: getattr(filters_obj, k) for k in SettingsBrowserFilters.FILTER_KEYS
        }

        # Last route — from the related SettingsBrowserLastRoute row.
        route_obj = instance.last_route  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        result["last_route"] = {
            "collection": route_obj.collection,
            "pks": tuple(route_obj.pks) if route_obj.pks else (0,),
            "page": route_obj.page,
        }

        return result

    @staticmethod
    def _reader_instance_to_dict(instance: SettingsReader) -> dict:
        """Convert a SettingsReader instance to the params dict."""
        return {key: getattr(instance, key) for key in instance.DIRECT_KEYS}

    # ── Load (read) ─────────────────────────────────────────────────

    def _load_settings_data(self, only: Sequence[str] | None = None) -> dict:
        """Load the settings dict from the view's own model."""
        instance = self._get_or_create_settings(
            self.MODEL,
            self.CLIENT,
            self.FILTER_ARGS,
            self.CREATE_ARGS,
            only=only,
        )
        if isinstance(instance, SettingsBrowser):
            return self.browser_instance_to_dict(instance)
        # Branch invariant: ``instance`` is a ``SettingsReader`` (the
        # only other concrete type in the union). ``_get_or_create_settings``'s
        # broad return type forces the cast.
        return self._reader_instance_to_dict(cast("SettingsReader", instance))

    def _load_browser_settings_data(self, only: Sequence[str] | None = None) -> dict:
        """Load settings from the browser model (for cross-reading)."""
        instance = cast(
            "SettingsBrowser",
            self._get_or_create_settings(
                self.BROWSER_MODEL,
                self.BROWSER_CLIENT,
                BROWSER_FILTER_ARGS,
                BROWSER_CREATE_ARGS,
                only=only,
            ),
        )
        return self.browser_instance_to_dict(instance)

    def get_from_settings(self, key: str, default=None, *, browser: bool = False):
        """Get one key from the session or its default."""
        if browser:
            stored = self._load_browser_settings_data()
            model = self.BROWSER_MODEL
        else:
            stored = self._load_settings_data()
            model = self.MODEL
        if stored:
            return stored.get(key, default)
        field = model._meta.get_field(key)
        return field.default

    def get_last_route(self) -> Mapping:
        """
        Get the last route from the browser session.

        Returns the user's persisted last_route when available; falls
        through to the admin-configured default for new users /
        cleared-cookie users / anonymous-pre-navigation requests.
        """
        if last_route := self.get_from_settings("last_route", browser=True):
            return last_route
        return self._get_admin_default_route()

    @classmethod
    def get_browser_factory_params(cls) -> dict:
        """
        Derive browser default params from model field metadata.

        The factory defaults, blind to the admin site defaults. OPDS start
        pages and previews use these so their params never change with the
        admin's choices.
        """
        result: dict = {}
        for key in SettingsBrowser.DIRECT_KEYS:
            result[key] = cls._get_field_default(SettingsBrowser, key)

        result["show"] = cls._get_factory_show()

        result["filters"] = {
            k: cls._get_field_default(SettingsBrowserFilters, k)
            for k in SettingsBrowserFilters.FILTER_KEYS
        }

        # Route-dict key → model field name (now identity — both the
        # route dict and the model column say ``collection``).
        last_route_fields = {"collection": "collection", "pks": "pks", "page": "page"}
        result["last_route"] = {
            key: cls._get_field_default(SettingsBrowserLastRoute, field)
            for key, field in last_route_fields.items()
        }

        return result

    @classmethod
    def get_browser_site_params(cls) -> dict:
        """
        Derive browser default params with the admin site defaults applied.

        Keeps every key the factory params carry, so a reset can index them
        all. ``table_columns`` stays the factory ``{}``: it is never seeded.
        """
        factory = cls.get_browser_factory_params()
        defaults = get_browser_defaults()
        read_state = defaults.pop("read_state")
        defaults.pop("table_columns")
        return {
            **factory,
            **defaults,
            "filters": {**factory["filters"], "read_state": read_state},
            "last_route": admin_default_route_for(defaults["top_collection"]),
        }

    def load_params_from_settings(self, only: Sequence[str] | None = None) -> dict:
        """Get session settings with defaults."""
        try:
            return self._load_settings_data(only=only)
        except Exception:
            logger.exception("Loading settings data from model")
            raise

    # ── Save (write) ────────────────────────────────────────────────

    @staticmethod
    def _save_browser_show(instance: SettingsBrowser, show_data: dict) -> bool:
        """
        Get-or-create a shared SettingsBrowserShow row and assign it.

        Returns True if the instance's ``show`` FK changed.
        """
        show_kwargs = {k: bool(show_data.get(k, False)) for k in _SHOW_KEYS}
        current = instance.show
        if current and all(getattr(current, k) == show_kwargs[k] for k in _SHOW_KEYS):
            return False
        show, _ = SettingsBrowserShow.objects.get_or_create(**show_kwargs)  # pyright: ignore[reportArgumentType]
        if instance.show_id == show.pk:  # pyright: ignore[reportAttributeAccessIssue]
            return False
        instance.show = show
        return True

    @staticmethod
    def _save_browser_filters(
        filters_obj: SettingsBrowserFilters,
        filters_data: dict,
    ) -> None:
        """Apply filter values from the params dict to the filters row."""
        dirty = False
        for key, value in filters_data.items():
            if key not in SettingsBrowserFilters.FILTER_KEYS:
                continue
            # Scalar-typed filters store the raw value; everything else is
            # the list-of-pks shape and gets coerced into a list.
            if key in _SCALAR_FILTER_KEYS:
                cleaned = value
            elif value:
                cleaned = [_stored_filter_value(item) for item in value]
            else:
                cleaned = []
            if getattr(filters_obj, key) != cleaned:
                setattr(filters_obj, key, cleaned)
                dirty = True
        if dirty:
            filters_obj.save()

    @staticmethod
    def _save_browser_last_route(
        route_obj: SettingsBrowserLastRoute,
        route_data: dict,
    ) -> None:
        """Apply last-route values from the params dict to the route row."""
        dirty = False
        if (
            "collection" in route_data
            and route_obj.collection != route_data["collection"]
        ):
            route_obj.collection = route_data["collection"]
            dirty = True
        if "pks" in route_data:
            pks_value = route_data["pks"]
            new_pks = tuple(pks_value) if pks_value else (0,)
            if tuple(route_obj.pks or ()) != new_pks:
                route_obj.pks = new_pks
                dirty = True
        if "page" in route_data and route_obj.page != route_data["page"]:
            route_obj.page = route_data["page"]
            dirty = True
        if dirty:
            # Scoped update: the full-row save rewrote created_at too.
            route_obj.save(update_fields=("collection", "pks", "page", "updated_at"))

    @staticmethod
    def _save_browser_settings_direct_key(key: str, data, instance):
        if key in data and getattr(instance, key) != data[key]:
            setattr(instance, key, data[key])
            return True
        return False

    @classmethod
    def _save_browser_settings_data(cls, instance: SettingsBrowser, data: dict) -> None:
        """Persist a params dict to a SettingsBrowser and its related rows."""
        dirty_fields = [
            key
            for key in instance.DIRECT_KEYS
            if cls._save_browser_settings_direct_key(key, data, instance)
        ]
        if "q" in data and instance.search != data["q"]:
            instance.search = data["q"]
            dirty_fields.append("search")
        show_data = data.get("show")
        if show_data and cls._save_browser_show(instance, show_data):
            dirty_fields.append("show")
        if dirty_fields:
            # Scoped update — the full-row save rewrote created_at.
            instance.save(update_fields=(*dirty_fields, "updated_at"))

        if filters_data := data.get("filters"):
            cls._save_browser_filters(instance.filters, filters_data)  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        if route_data := data.get("last_route"):
            cls._save_browser_last_route(instance.last_route, route_data)  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]

    @staticmethod
    def _save_reader_settings_data(instance: SettingsReader, data: dict) -> None:
        """Persist a params dict to a SettingsReader row."""
        for key in instance.DIRECT_KEYS:
            if key in data:
                setattr(instance, key, data[key])
        instance.save()

    def _save_settings_data(self, data: dict) -> None:
        """Persist the settings dict to the view's own model."""
        instance = self._get_or_create_settings(
            self.MODEL,
            self.CLIENT,
            self.FILTER_ARGS,
            self.CREATE_ARGS,
        )
        if isinstance(instance, SettingsBrowser):
            self._save_browser_settings_data(instance, data)
        else:
            # Same branch invariant as ``_load_settings_data``.
            self._save_reader_settings_data(cast("SettingsReader", instance), data)

    def save_params_to_settings(
        self,
        params,
        *,
        defer_last_route: bool = False,
    ) -> None:  # reader session & browser final
        """
        Save the session from params with defaults for missing values.

        ``defer_last_route`` drops the route from the synchronous save —
        browse GETs queue it to the librarian writer instead so the read
        path never waits on the WAL writer lock.
        """
        try:
            # Deepcopy this so serializing the values later for http response doesn't alter them
            data = deepcopy(dict(params))
            if defer_last_route:
                data.pop("last_route", None)
            self._save_settings_data(data)
        except Exception as exc:
            logger.warning(f"Saving params to session: {exc}")
