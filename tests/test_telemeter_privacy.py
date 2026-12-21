"""
The anonymous stats payload must never carry private information.

Seeds a sentinel into every admin-authored string codex stores -- credentials,
urls, claim names, group names, banner text, api key, library paths -- and
asserts none of them reach the wire. Then walks the payload and requires every
leaf to be a number, a boolean, or a string drawn from a closed vocabulary.

If a new stat legitimately needs a new kind of string, add its vocabulary to
one of the ``_vocabularies`` sources deliberately. Do not widen the walk.
"""

import json
from datetime import timedelta
from typing import Final, override
from uuid import uuid4

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils import timezone

from codex.choices.admin import AdminFlagChoices
from codex.choices.api_key import ApiKeyScope
from codex.collection import Collection
from codex.librarian.telemeter.stats import CodexStats
from codex.models.admin import (
    AdminFlag,
    ComicboxTaggingDefaults,
    EmailSettings,
    OIDCSettings,
    SettingsDefaults,
)
from codex.models.api_key import UserApiKey
from codex.models.bookmark import Bookmark
from codex.models.collections import Imprint, Publisher, Series, Volume
from codex.models.comic import Comic
from codex.models.identifier import Identifier, IdentifierSource, IdentifierType
from codex.models.library import Library
from codex.models.readinglist import (
    ReadingList,
    ReadingListEntry,
    ReadingListSource,
    ReadingListSourceKind,
)
from codex.models.settings import (
    SettingsBrowser,
    SettingsBrowserFilters,
    SettingsBrowserShow,
)
from tests.api_key_factory import make_api_key
from tests.tmp_dirs import tmp_dir

# Anything containing this must never appear in the payload.
SENTINEL: Final = "XXSENTINELXX"

# A real directory, because Comic.presave stats the file it points at.
_LIBRARY_DIR: Final = tmp_dir("codex.tests.telemeter-privacy")

# The saved view counts, which every payload carries, zero or not.
_SAVED_VIEW_KEYS: Final = (
    "saved_view_count",
    "saved_view_user_count",
    "opds_saved_view_count",
    "opds_saved_view_user_count",
)

# Keys whose values are free-form by nature and safe: version strings and the
# platform description, which carry no user or install identity.
_PLATFORM_KEYS: Final = frozenset(
    {"machine", "name", "release", "python_version", "codex_version"}
)

# The only payload dicts whose *keys* come from data rather than from code.
# Everywhere else a key is a field name chosen in codex's source, so checking
# it proves nothing. These are the ones that must stay closed-vocabulary.
_BUCKET_PATHS: Final = frozenset(
    {
        "stats.file_types",
        "stats.identifiers",
        "stats.usage.list_items",
        "stats.usage.list_sources",
        "stats.tagging.default_sources",
        "stats.sessions.top_collection",
        "stats.sessions.order_by",
        "stats.sessions.view_mode",
        "stats.sessions.table_cover_size",
        "stats.sessions.fit_to",
        "stats.sessions.reading_direction",
        # per_user draws on the same closed vocabularies as sessions, counted
        # in users instead of rows. No vocabulary widening is needed: the
        # choices sources already cover every key, and _LITERALS covers the
        # "" that the live/global buckets carry for "never touched".
        "stats.per_user.browser_top_collection_users",
        "stats.per_user.browser_chosen_top_collection_users",
        "stats.per_user.browser_order_by_users",
        "stats.per_user.browser_chosen_order_by_users",
        "stats.per_user.browser_view_mode_users",
        "stats.per_user.browser_chosen_view_mode_users",
        "stats.per_user.browser_table_cover_size_users",
        "stats.per_user.browser_chosen_table_cover_size_users",
        "stats.per_user.browser_show_missing_issues_users",
        "stats.per_user.browser_chosen_show_missing_issues_users",
        # Keyed by a filter's name: the columns of SettingsBrowserFilters,
        # fixed in codex source. What a filter is set to is never a key.
        "stats.per_user.browser_filter_users",
        "stats.per_user.browser_match_all_users",
        "stats.per_user.reader_global_fit_to_users",
        "stats.per_user.reader_chosen_fit_to_users",
        "stats.per_user.reader_global_two_pages_users",
        "stats.per_user.reader_chosen_two_pages_users",
        "stats.per_user.reader_global_reading_direction_users",
        "stats.per_user.reader_chosen_reading_direction_users",
        "stats.per_user.reader_global_page_transition_users",
        "stats.per_user.reader_chosen_page_transition_users",
        "stats.per_user.reader_global_cache_book_users",
        "stats.per_user.reader_chosen_cache_book_users",
    }
)


# Strings the payload may carry that belong to no enum: the empty value, the
# collapsed-unknown buckets, and serialized booleans.
_LITERALS: Final = frozenset({"", "other", "true", "false", "unknown"})

# OIDC client authentication methods, a closed vocabulary from the spec.
_OIDC_AUTH_METHODS: Final = frozenset(
    {
        "client_secret_basic",
        "client_secret_post",
        "client_secret_jwt",
        "private_key_jwt",
        "none",
    }
)


def _enum_values(*enums) -> set[str]:
    """Every member value across the given enums."""
    return {member.value for enum in enums for member in enum}


def _choice_vocabularies() -> set[str]:
    """Collect the enums and choice tuples codex defines in its own source."""
    from codex.choices.browser import (
        BROWSER_ORDER_BY_CHOICES,
        BROWSER_READ_STATE_FILTER_CHOICES,
        BROWSER_TABLE_COVER_SIZE_CHOICES,
        BROWSER_VIEW_MODE_CHOICES,
    )
    from codex.choices.reader import READER_CHOICES
    from codex.models.choices import FileTypeChoices

    values = _enum_values(Collection, IdentifierType)
    values |= {value.lower() for value in _enum_values(FileTypeChoices)}
    values |= set(BROWSER_ORDER_BY_CHOICES)
    values |= set(BROWSER_VIEW_MODE_CHOICES)
    values |= set(BROWSER_TABLE_COVER_SIZE_CHOICES)
    values |= {key.lower() for key in BROWSER_READ_STATE_FILTER_CHOICES}
    return values | {
        value.lower() for choices in READER_CHOICES.values() for value in choices
    }


def _identifier_bucket_vocabulary() -> set[str]:
    """Cross the two closed vocabularies an "<source>:<id_type>" bucket key joins."""
    from comicbox.enums.maps.identifiers import ID_SOURCE_NAME_MAP

    sources = {source.value for source in ID_SOURCE_NAME_MAP} | {"other"}
    kinds = _enum_values(IdentifierType) | {"other"}
    return {f"{source}:{kind}" for source in sources for kind in kinds}


def _reading_vocabularies() -> set[str]:
    """Collect the reading list source kinds and the browser's filter names."""
    return _enum_values(ReadingListSourceKind) | {
        field.name for field in SettingsBrowserFilters._meta.concrete_fields
    }


def _tagging_vocabularies() -> set[str]:
    """Tagging modes, plus the comicbox source names used as bucket keys."""
    from comicbox.formats.base.online import SOURCE_NAMES

    return set(SOURCE_NAMES) | _enum_values(
        ComicboxTaggingDefaults.MatchModeChoices,
        ComicboxTaggingDefaults.PromptsModeChoices,
        ComicboxTaggingDefaults.EffortChoices,
    )


def _vocabularies() -> frozenset[str]:
    """Every closed vocabulary a payload string may be drawn from."""
    from codex.models.age_rating import AgeRatingMetron

    values = set(_LITERALS | _OIDC_AUTH_METHODS)
    values |= _choice_vocabularies()
    values |= _identifier_bucket_vocabulary()
    values |= _tagging_vocabularies()
    values |= _reading_vocabularies()
    values |= set(AgeRatingMetron.objects.values_list("name", flat=True))
    return frozenset(values)


class TelemeterPrivacyTestCase(TestCase):
    """Assert the stats payload leaks nothing an administrator typed."""

    @override
    def setUp(self) -> None:
        from codex.startup import init_admin_flags, init_timestamps

        init_admin_flags()
        init_timestamps()
        _LIBRARY_DIR.mkdir(exist_ok=True, parents=True)
        self._seed_secrets()

    @staticmethod
    def _set_singleton(model, **fields) -> None:
        """Update the singleton row, which migrations may already have made."""
        row = model.objects.first() or model()
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()

    @classmethod
    def _seed_secrets(cls) -> None:
        """Put a sentinel in every admin-authored string codex stores."""
        cls._set_singleton(
            ComicboxTaggingDefaults,
            metron_key=f"{SENTINEL}-metron-key",
            comicvine_key=f"{SENTINEL}-comicvine-key",
            versedb_key=f"{SENTINEL}-versedb-key",
            comicvine_url=f"https://{SENTINEL}-comicvine.example.com",
            default_sources=["metron", f"{SENTINEL}-source"],
            # The columns carry choices, but a restore or a hand edit can
            # store anything in them.
            default_match_mode=f"{SENTINEL}-match-mode",
            default_prompts_mode=f"{SENTINEL}-prompts-mode",
            default_effort=f"{SENTINEL}-effort",
        )
        cls._set_singleton(
            OIDCSettings,
            enabled=True,
            provider_name=f"{SENTINEL}-provider",
            server_url=f"https://{SENTINEL}-idp.example.com",
            client_id=f"{SENTINEL}-client-id",
            client_secret=f"{SENTINEL}-client-secret",
            scope=f"openid {SENTINEL}-scope",
            username_claim=f"{SENTINEL}-claim",
            groups_claim=f"{SENTINEL}-groups",
            admin_group=f"{SENTINEL}-admins",
            token_auth_method=f"{SENTINEL}-auth-method",
        )
        cls._set_singleton(
            EmailSettings,
            host=f"smtp.{SENTINEL}.example.com",
            user=f"{SENTINEL}-smtp-user",
            password=f"{SENTINEL}-smtp-password",
            from_address=f"{SENTINEL}@example.com",
            subject_prefix=f"[{SENTINEL}] ",
        )
        # Closed-enum site defaults plus a table_columns dict, which must
        # never be sent -- only folded into the customized boolean.
        cls._set_singleton(
            SettingsDefaults,
            top_collection="series",
            read_state="UNREAD",
            table_columns={"folders": ["cover", "name"]},
        )
        AdminFlag.objects.filter(key=AdminFlagChoices.BANNER_TEXT.value).update(
            value=f"{SENTINEL}-banner"
        )
        library = Library.objects.create(path=str(_LIBRARY_DIR), read_only=True)
        source = IdentifierSource.objects.create(name=f"{SENTINEL}-source")
        Identifier.objects.create(
            source=source,
            id_type=IdentifierType.ISSUE.value,
            key=f"{SENTINEL}-id",
            url=f"https://{SENTINEL}.example.com/1",
        )
        cls._seed_comic(library)
        cls._seed_list()

    @staticmethod
    def _show() -> SettingsBrowserShow:
        """Get the show-flags row every seeded browser settings row points at."""
        show, _ = SettingsBrowserShow.objects.get_or_create(
            publishers=True, imprints=False, series=True, volumes=False
        )
        return show

    @classmethod
    def _seed_list(cls) -> None:
        """
        Put a sentinel in a personal list's name and its item's identity.

        A list's name is free text its user typed, and an item's identity
        holds library names and paths. The usage counts are taken from those
        tables, so without a row the sentinel walk could not tell a count of
        lists from a report of their names.
        """
        user = User.objects.create(username=f"{SENTINEL}-user")
        reading_list = ReadingList.objects.create(user=user, name=f"{SENTINEL}-list")
        ReadingListSource.objects.create(
            reading_list=reading_list,
            kind=ReadingListSourceKind.COLLECTION,
            collection=Collection.SERIES.value,
            target_id=1,
            ref=f'["{SENTINEL}-publisher"]',
            document={"label": f"{SENTINEL}-series"},
        )
        # An issue the user put on the list by hand: its series name is a
        # library name, and with no comic it is a missing issue.
        ReadingListEntry.objects.create(
            reading_list=reading_list,
            series_name=f"{SENTINEL}-series",
            issue="1",
            reference={"series": f"{SENTINEL}-series"},
        )
        # The user's settings: a search they typed, a filter on that list,
        # and a match-all switch naming something that is not a filter.
        show = cls._show()
        browser = SettingsBrowser.objects.create(
            user=user, show=show, search=f"{SENTINEL}-search"
        )
        SettingsBrowserFilters.objects.create(
            browser=browser,
            reading_lists=[reading_list.pk],
            match_all=["reading_lists", f"{SENTINEL}-filter"],
        )
        # A saved view placed on the OPDS start pages. Its name and search
        # are text the user typed; only the view and its user are counted.
        SettingsBrowser.objects.create(
            user=user,
            show=show,
            name=f"{SENTINEL}-saved-view",
            search=f"{SENTINEL}-saved-search",
            opds_start=True,
        )
        # An API key's name is free text too, and its prefix is part of a
        # credential. One of each scope, seeded on the same user so the user
        # count is one; the device and universal keys have been used, so
        # their timestamps are set and must not be what is reported.
        device, _ = UserApiKey.create_for_user(user, f"{SENTINEL}-device-key")
        universal = make_api_key(
            user, f"{SENTINEL}-universal", ApiKeyScope.UNIVERSAL, f"{SENTINEL}-token"
        )
        make_api_key(
            user, f"{SENTINEL}-stats", ApiKeyScope.STATS, f"{SENTINEL}-stats-key"
        )
        UserApiKey.objects.filter(pk__in=(device.pk, universal.pk)).update(
            last_used_at=timezone.now()
        )

    @staticmethod
    def _seed_comic(library: Library) -> None:
        """
        Put a sentinel in the comic columns the newer counts are taken from.

        Without a comic row the two columns whose signal is "how many comics
        carry one" -- manga_volume and urls -- are never populated, so the
        sentinel walk could not tell a count of them from a report of them.
        The whole publisher chain is required: Comic's group FKs are not
        nullable, and the file has to exist because presave stats it -- so the
        sentinel goes in the filename rather than in an imaginary path.
        """
        publisher = Publisher.objects.create(name=f"{SENTINEL}-publisher")
        imprint = Imprint.objects.create(
            name=f"{SENTINEL}-imprint", publisher=publisher
        )
        series = Series.objects.create(
            name=f"{SENTINEL}-series", imprint=imprint, publisher=publisher
        )
        volume = Volume.objects.create(
            name="2026", series=series, imprint=imprint, publisher=publisher
        )
        comic_path = _LIBRARY_DIR / f"{SENTINEL}-comic.cbz"
        comic_path.touch()
        Comic.objects.create(
            library=library,
            path=str(comic_path),
            issue_number=1,
            name=f"{SENTINEL}-title",
            publisher=publisher,
            imprint=imprint,
            series=series,
            volume=volume,
            size=100,
            manga="Yes",
            manga_volume=f"{SENTINEL}-manga-volume",
            urls=[f"https://{SENTINEL}.example.com/comic"],
        )

    @staticmethod
    def _walk(node, path: str, leaves: list[tuple[str, object]]) -> None:
        """Collect every value, plus the keys of data-derived count buckets."""
        if isinstance(node, dict):
            in_bucket = path in _BUCKET_PATHS
            for key, value in node.items():
                if in_bucket:
                    leaves.append((f"{path}[key]", key))
                TelemeterPrivacyTestCase._walk(value, f"{path}.{key}", leaves)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                TelemeterPrivacyTestCase._walk(value, f"{path}[{index}]", leaves)
        else:
            leaves.append((path, node))

    def test_no_sentinel_in_payload(self) -> None:
        """No admin-authored string reaches the serialized payload."""
        payload = json.dumps(
            {"stats": CodexStats().get(), "uuid": str(uuid4())}, default=str
        )
        assert SENTINEL not in payload

    def test_personal_lists_report_counts_only(self) -> None:
        """Lists are counted; the per-collection bucket is the only dict."""
        usage = CodexStats().get()["usage"]
        assert usage["personal_list_count"] == 1
        assert usage["personal_list_user_count"] == 1
        assert usage["list_item_count"] == 1
        assert usage["list_items"] == {Collection.SERIES.value: 1}
        assert usage["list_sources"] == {ReadingListSourceKind.COLLECTION.value: 1}
        assert usage["personal_list_entry_count"] == 1
        assert usage["list_entry_count"] == 1
        assert usage["list_entry_missing_count"] == 1

    def test_an_unknown_source_kind_folds_into_other(self) -> None:
        """The source bucket's keys come from the source kind vocabulary."""
        reading_list = ReadingList.objects.get()
        ReadingListSource.objects.create(
            reading_list=reading_list, kind=f"{SENTINEL}-kind", ref="other"
        )
        usage = CodexStats().get()["usage"]
        assert usage["list_sources"] == {
            ReadingListSourceKind.COLLECTION.value: 1,
            "other": 1,
        }
        assert SENTINEL not in json.dumps(usage)

    def test_live_entries_are_not_issues_people_added(self) -> None:
        """An item's live entries count as issues, not as hand-added ones."""
        reading_list = ReadingList.objects.get()
        item = ReadingListSource.objects.get()
        ReadingListEntry.objects.create(
            reading_list=reading_list, live_source=item, position=1
        )
        usage = CodexStats().get()["usage"]
        assert usage["list_entry_count"] == 2  # noqa: PLR2004
        assert usage["personal_list_entry_count"] == 1
        # A live entry with no comic is dangling, never missing.
        assert usage["list_entry_missing_count"] == 1

    def test_filters_report_names_and_user_counts_only(self) -> None:
        """A filter is named by its column; what it is set to stays put."""
        per_user = CodexStats().get()["per_user"]
        assert per_user["browser_filter_users"] == {"reading_lists": 1}
        assert per_user["browser_match_all_users"] == {"other": 1, "reading_lists": 1}

    def test_tagging_modes_outside_their_vocabulary_report_other(self) -> None:
        """A drifted mode column reports "other", never what it holds."""
        tagging = CodexStats().get()["tagging"]
        assert tagging["default_match_mode"] == "other"
        assert tagging["default_prompts_mode"] == "other"
        assert tagging["default_effort"] == "other"

    def test_the_first_source_is_a_registered_name_or_other(self) -> None:
        """The top-priority source is named only from the registry."""
        assert CodexStats().get()["tagging"]["default_source_first"] == "metron"
        defaults = ComicboxTaggingDefaults.objects.get()
        defaults.default_sources = [f"{SENTINEL}-source", "metron"]
        defaults.save()
        assert CodexStats().get()["tagging"]["default_source_first"] == "other"
        defaults.default_sources = []
        defaults.save()
        assert CodexStats().get()["tagging"]["default_source_first"] == ""

    def test_an_unknown_item_collection_folds_into_other(self) -> None:
        """
        The bucket's keys come from the item collection vocabulary.

        Every writer validates the column today, but the module clamps
        every other data-keyed bucket, and a stored value can be anything.
        """
        reading_list = ReadingList.objects.get()
        ReadingListSource.objects.create(
            reading_list=reading_list,
            kind=ReadingListSourceKind.COLLECTION,
            collection=f"{SENTINEL}-collection",
            target_id=2,
            ref="other",
        )
        usage = CodexStats().get()["usage"]
        assert usage["list_items"] == {Collection.SERIES.value: 1, "other": 1}
        assert SENTINEL not in json.dumps(usage)

    def test_api_keys_report_counts_only(self) -> None:
        """
        Report integers and one boolean.

        The names are the sentinel; the closed-vocabulary walk covers the
        prefixes and timestamps. Device counts leave the other scopes out.
        """
        stats = CodexStats().get()
        usage = stats["usage"]
        assert usage["device_key_count"] == 1
        assert usage["device_key_user_count"] == 1
        assert usage["device_key_used_count"] == 1
        assert usage["universal_key_used_count"] == 1
        assert stats["admin_flags"]["api_key_set"] is True

    def test_saved_views_report_counts_only(self) -> None:
        """
        Count registered users' saved views and the ones placed on OPDS.

        The seeded user holds one placed view. Another user holds two, one of
        them placed; a third has only the unnamed live row, which is not a
        saved view. An anonymous session's view is not counted, and is marked
        placed, which codex never writes, to show the OPDS counts share the
        registered-users filter.
        """
        show = self._show()
        two_views = User.objects.create(username=f"{SENTINEL}-two-views")
        SettingsBrowser.objects.create(
            user=two_views, show=show, name=f"{SENTINEL}-placed", opds_start=True
        )
        SettingsBrowser.objects.create(
            user=two_views, show=show, name=f"{SENTINEL}-unplaced"
        )
        live_only = User.objects.create(username=f"{SENTINEL}-live-only")
        SettingsBrowser.objects.create(user=live_only, show=show)
        session = Session.objects.create(
            session_key=f"{SENTINEL}-session",
            session_data="",
            expire_date=timezone.now() + timedelta(days=1),
        )
        SettingsBrowser.objects.create(
            session=session, show=show, name=f"{SENTINEL}-anonymous", opds_start=True
        )

        stats = CodexStats().get()
        usage = stats["usage"]
        assert {key: usage[key] for key in _SAVED_VIEW_KEYS} == {
            "saved_view_count": 3,
            "saved_view_user_count": 2,
            "opds_saved_view_count": 2,
            "opds_saved_view_user_count": 2,
        }
        assert SENTINEL not in json.dumps(stats, default=str)

    def test_no_saved_views_still_sends_every_count(self) -> None:
        """
        An install with no saved views sends all four counts as zero.

        Present, not absent: chronicle reads an absent key as "this codex is
        too old to say". The seeded user keeps their unnamed live row, which
        is not a saved view.
        """
        SettingsBrowser.objects.exclude(name="").delete()
        usage = CodexStats().get()["usage"]
        assert {key: usage[key] for key in _SAVED_VIEW_KEYS} == dict.fromkeys(
            _SAVED_VIEW_KEYS, 0
        )

    def test_page_bookmarks_report_counts_only(self) -> None:
        """
        Count page bookmarks and the registered users who keep any.

        A bookmark's name is text its owner typed. The seeded user marks two
        pages and another user one; an anonymous session's mark counts as a
        bookmark but not as a user.
        """
        comic = Comic.objects.get()
        seeded = User.objects.get(username=f"{SENTINEL}-user")
        other = User.objects.create(username=f"{SENTINEL}-other-reader")
        session = Session.objects.create(
            session_key=f"{SENTINEL}-session",
            session_data="",
            expire_date=timezone.now() + timedelta(days=1),
        )
        Bookmark.objects.create(
            user=seeded, comic=comic, page=0, name=f"{SENTINEL}-cover"
        )
        Bookmark.objects.create(
            user=seeded, comic=comic, page=3, name=f"{SENTINEL}-splash"
        )
        Bookmark.objects.create(
            user=other, comic=comic, page=3, name=f"{SENTINEL}-other"
        )
        Bookmark.objects.create(
            session=session, comic=comic, page=1, name=f"{SENTINEL}-anonymous"
        )

        stats = CodexStats().get()
        usage = stats["usage"]
        keys = ("page_bookmark_count", "page_bookmark_user_count")
        assert {key: usage[key] for key in keys} == {
            "page_bookmark_count": 4,
            "page_bookmark_user_count": 2,
        }
        assert SENTINEL not in json.dumps(stats, default=str)

    def test_unknown_identifier_source_collapsed(self) -> None:
        """A source name from a comic file is replaced by "other"."""
        identifiers = CodexStats().get()["identifiers"]
        assert identifiers
        for key in identifiers:
            assert SENTINEL not in key
        assert f"other:{IdentifierType.ISSUE.value}" in identifiers

    def test_every_leaf_is_a_number_bool_or_closed_vocabulary(self) -> None:
        """Walk the payload; no value may be an open-ended string."""
        vocabularies = {value.lower() for value in _vocabularies()}
        leaves: list[tuple[str, object]] = []
        self._walk(CodexStats().get(), "stats", leaves)
        assert leaves

        unexpected = []
        for path, value in leaves:
            if isinstance(value, bool | int | float) or value is None:
                continue
            if not isinstance(value, str):
                unexpected.append((path, value))
                continue
            if path.rsplit(".", 1)[-1] in _PLATFORM_KEYS:
                continue
            if value.lower() not in vocabularies:
                unexpected.append((path, value))
        assert not unexpected, f"open-ended strings in payload: {unexpected}"

    def test_site_defaults_report_closed_enums_and_a_boolean(self) -> None:
        """The site defaults ship as enum keys and one flag, never the columns."""
        flags = CodexStats().get()["admin_flags"]
        assert flags["browser_default_collection"] == "series"
        assert flags["browser_default_read_state_filter"] == "UNREAD"
        assert flags["settings_defaults_customized"] is True
        payload = json.dumps(CodexStats().get(), default=str)
        assert "table_columns" not in payload
        assert "child_count" not in payload

    def test_unknown_site_default_reports_other(self) -> None:
        """A drifted stored value collapses to "other"."""
        SettingsDefaults.objects.filter(pk=1).update(
            top_collection=f"{SENTINEL}-top", read_state=f"{SENTINEL}-read-state"
        )
        flags = CodexStats().get()["admin_flags"]
        assert flags["browser_default_collection"] == "other"
        assert flags["browser_default_read_state_filter"] == "other"

    def test_factory_site_defaults_are_not_customized(self) -> None:
        SettingsDefaults.objects.all().delete()
        SettingsDefaults().save()
        flags = CodexStats().get()["admin_flags"]
        assert flags["settings_defaults_customized"] is False
        assert flags["browser_default_read_state_filter"] == ""

    @staticmethod
    def _declared_field_names() -> frozenset[str]:
        """Every key name StatsSerializer declares, at any nesting depth."""
        from rest_framework.serializers import Serializer

        from codex.serializers.admin.stats import StatsSerializer

        names: set[str] = set()

        def walk(serializer) -> None:
            for name, field in serializer.get_fields().items():
                names.add(name)
                if isinstance(field, Serializer):
                    walk(field)

        walk(StatsSerializer())
        return frozenset(names)

    @classmethod
    def _undeclared_keys(cls, node, path: str, declared, found: list) -> None:
        """Collect dict keys that are neither declared fields nor bucket keys."""
        if not isinstance(node, dict):
            return
        if path in _BUCKET_PATHS:
            # Registered bucket: its keys are data, and the vocabulary walk
            # checks them.
            return
        for key, value in node.items():
            if key not in declared:
                found.append(f"{path}.{key}")
            cls._undeclared_keys(value, f"{path}.{key}", declared, found)

    def test_no_unregistered_data_keyed_bucket(self) -> None:
        """
        A count bucket missing from _BUCKET_PATHS is checked by nothing.

        Its keys never become leaf values, so the vocabulary walk skips them,
        and the sentinel test only seeds admin config -- not publisher, series
        or user rows. So instead of trusting _BUCKET_PATHS to describe itself,
        require every key in the payload to be either a field name declared in
        StatsSerializer or a key inside a registered bucket. A new bucket of
        library-sourced names satisfies neither.
        """
        declared = self._declared_field_names()
        found: list[str] = []
        self._undeclared_keys(CodexStats().get(), "stats", declared, found)
        assert not found, (
            "payload keys that are neither declared serializer fields nor "
            f"registered bucket keys: {sorted(found)}"
        )

    def test_the_bucket_check_catches_an_unregistered_bucket(self) -> None:
        """Prove the check above can actually fail."""
        payload = CodexStats().get()
        payload["usage"]["top_publishers"] = {"Marlow Comics": 10}
        found: list[str] = []
        self._undeclared_keys(payload, "stats", self._declared_field_names(), found)
        assert "stats.usage.top_publishers" in found
        assert "stats.usage.top_publishers.Marlow Comics" in found
