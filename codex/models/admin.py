"""Admin models."""

from typing import override

from comicbox.config.online import MatchMode
from django.db.models import (
    SET_NULL,
    BooleanField,
    CharField,
    DateTimeField,
    ForeignKey,
    Index,
    JSONField,
    PositiveSmallIntegerField,
    Q,
    TextChoices,
    URLField,
)
from django.utils.translation import gettext_lazy as _

from codex.choices.admin import AdminFlagChoices
from codex.choices.browser import (
    BROWSER_READ_STATE_FILTER_CHOICES,
    BROWSER_TOP_COLLECTION_CHOICES,
    BROWSER_VIEW_MODE_CHOICES,
    SETTINGS_DEFAULTS_ORDER_BY_CHOICES,
)
from codex.choices.limits import OIDC_URL_MAX_LENGTH
from codex.choices.statii import ADMIN_STATUS_TITLES
from codex.models.age_rating import AgeRatingMetron
from codex.models.base import MAX_FIELD_LEN, MAX_NAME_LEN, BaseModel
from codex.models.choices import (
    ReadingDirectionChoices,
    max_choices_len,
    text_choices_from_enum,
    text_choices_from_map,
)
from codex.models.fields import EncryptedCharField
from codex.models.settings import FitToChoices
from codex.util import is_docker

__all__ = (
    "AdminFlag",
    "ComicboxTaggingDefaults",
    "EmailSettings",
    "LibrarianStatus",
    "OIDCSettings",
    "SettingsDefaults",
    "ThrottleSettings",
    "Timestamp",
)


class AdminFlag(BaseModel):
    """
    Flags set by administrators.

    Some flag keys use the free-form :attr:`value` string (e.g. Banner Text),
    some use only the :attr:`on` boolean. The two age-rating flags
    (``AGE_RATING_DEFAULT``, ``ANONYMOUS_USER_AGE_RATING``) use
    :attr:`age_rating_metron` — a typed FK to the :class:`AgeRatingMetron`
    lookup table — so the ACL filter and the UI both operate on real rows
    instead of name strings. ``SET_NULL`` on delete: if the target metron
    row ever disappears, the flag falls back to its seeded default at the
    next boot.
    """

    FALSE_DEFAULTS = frozenset(
        {AdminFlagChoices.KOREADER_SYNC, AdminFlagChoices.REGISTER_VERIFICATION}
    )
    # Auto Update installs a new codex over the running one, which is what
    # a pip, pipx or uv install wants and is why it seeds on. A container
    # is an immutable deployment: an in-place upgrade lives until the next
    # restart replaces it with the image again, so docker seeds it off and
    # updates by pulling a new image instead.
    DOCKER_FALSE_DEFAULTS = frozenset({AdminFlagChoices.AUTO_UPDATE})

    key = CharField(
        db_index=True,
        max_length=max_choices_len(AdminFlagChoices),
        choices=AdminFlagChoices.choices,
    )
    on = BooleanField(default=True)
    value = CharField(max_length=MAX_NAME_LEN, default="", blank=True)
    age_rating_metron = ForeignKey(
        AgeRatingMetron,
        db_index=True,
        null=True,
        blank=True,
        default=None,
        on_delete=SET_NULL,
    )

    @classmethod
    def false_defaults(cls) -> frozenset[AdminFlagChoices]:
        """Flag keys that seed off on this install."""
        if is_docker():
            return cls.FALSE_DEFAULTS | cls.DOCKER_FALSE_DEFAULTS
        return cls.FALSE_DEFAULTS

    class Meta(BaseModel.Meta):
        """Constraints."""

        unique_together = ("key",)


class ComicboxTaggingDefaults(BaseModel):
    """Singleton model for default comicbox tagging options and credentials."""

    # comicbox's match modes, ask through eager, so a mode it adds reaches
    # the admin page without a hand-synced copy. Ask auto-writes nothing
    # and prompts for every match; comicbox 5.3.1 accepts it from a session
    # with a prompt handler, which codex always supplies.
    MatchModeChoices = text_choices_from_enum(MatchMode, "MatchModeChoices")

    class PromptsModeChoices(TextChoices):
        """Prompt behavior options for online tagging."""

        ASK = "ask", _("Ask")
        NEVER = "never", _("Never")

    class EffortChoices(TextChoices):
        """
        How much API budget to spend per comic (mirrors comicbox.Effort).

        Only bites on sources that fan out per candidate, which today
        means Comic Vine. Metron and VerseDB ignore it.

        Unset is not the same as Balanced. Naming any value pins it, and
        comicbox reads a pin as a decision to leave alone; left unset it
        spends a balanced budget on an ordinary run and drops to minimal
        on one large enough to otherwise stretch into hours of Comic Vine
        rate limiting.
        """

        AUTO = "", _("Auto")
        MINIMAL = "minimal", _("Minimal")
        BALANCED = "balanced", _("Balanced")
        THOROUGH = "thorough", _("Thorough")

    default_formats = JSONField(default=list)
    delete_original = BooleanField(default=True)
    # Rename archives to the comicbox (comicfn2dict) filename scheme after a
    # tag write. Admin default that pre-seeds the per-operation toggle.
    rename_files = BooleanField(default=False)
    default_match_mode = CharField(
        max_length=MAX_FIELD_LEN,
        choices=MatchModeChoices.choices,
        default=MatchMode.AUTO.value,
    )
    default_prompts_mode = CharField(
        max_length=MAX_FIELD_LEN,
        choices=PromptsModeChoices.choices,
        default=PromptsModeChoices.ASK,
    )
    default_effort = CharField(
        max_length=MAX_FIELD_LEN,
        choices=EffortChoices.choices,
        default=EffortChoices.AUTO,
        blank=True,
    )
    # Enabled sources in priority order: the order they run in and, when
    # merging, which one wins where they disagree.
    default_sources = JSONField(default=list)
    # When True, query every enabled source per comic and merge the results
    # (comicbox first_wins=False) instead of stopping at the first match, the
    # higher-priority source winning where they disagree. More complete
    # metadata, but roughly multiplies online API calls by the number of
    # enabled sources. Admin default; overridable per scan.
    merge_all_sources = BooleanField(default=False)

    metron_key = EncryptedCharField()
    comicvine_key = EncryptedCharField()
    # comicbox also takes a versedb_url, but no VerseDB mirror exists.
    versedb_key = EncryptedCharField()
    # Points simyan at a Comic Vine proxy or mirror instead of the public API.
    # Not a secret, and the admin form echoes it back as a placeholder, so it
    # stays a plain URLField. Metron has no twin: mokkari hardcodes its
    # endpoint, so a custom URL there was always a no-op.
    comicvine_url = URLField(max_length=256, blank=True, default="")

    # Active session id + pending prompts used to live here. They are
    # transient operational state — they only matter while a tagging
    # job is in flight — so they moved to the Django cache. See
    # ``codex.librarian.onlinetag.session_state``.

    @override
    def save(self, *args, **kwargs):
        """Enforce singleton: always use pk=1."""
        self.pk = 1
        super().save(*args, **kwargs)

    class Meta(BaseModel.Meta):
        """Constraints."""

        verbose_name_plural = "ComicboxTaggingDefaults"


class EmailSettings(BaseModel):
    """
    Singleton SMTP configuration for outbound email.

    Read by :class:`codex.mail.DBEmailBackend` on each send so admin
    edits take effect on the next message without restart. When ``host``
    or ``from_address`` is blank the backend short-circuits to a no-op
    and feature gates (registration verification, password reset link)
    fall back to *off* — see :func:`codex.settings.db.email_enabled`.

    ``password`` is encrypted at rest via :class:`EncryptedCharField`
    using ``FIELD_ENCRYPTION_KEY``.
    """

    host = CharField(max_length=MAX_NAME_LEN, blank=True, default="")
    port = PositiveSmallIntegerField(default=587)
    user = CharField(max_length=MAX_NAME_LEN, blank=True, default="")
    password = EncryptedCharField()
    use_tls = BooleanField(default=True)
    use_ssl = BooleanField(default=False)
    timeout = PositiveSmallIntegerField(default=10)
    from_address = CharField(max_length=MAX_NAME_LEN, blank=True, default="")
    subject_prefix = CharField(max_length=MAX_FIELD_LEN, blank=True, default="[Codex] ")

    @override
    def save(self, *args, **kwargs):
        """Enforce singleton: always use pk=1."""
        self.pk = 1
        super().save(*args, **kwargs)

    class Meta(BaseModel.Meta):
        """Constraints."""

        verbose_name_plural = "EmailSettings"


class OIDCSettings(BaseModel):
    """
    Singleton OIDC (SSO) client configuration.

    The sole source of OIDC config — edited in the Admin UI Auth tab and
    read at request time (``codex.settings.db.get_oidc_settings``), so
    enabling, disabling, or repointing the identity provider takes
    effect on the next request without a restart. Toggling only adds or
    removes a login method: existing sessions and local password login
    are unaffected, so an admin cannot lock themselves out here.

    OIDC is effectively enabled only when ``enabled`` AND ``server_url``
    AND ``client_id`` are all set — see
    :func:`codex.settings.db.oidc_enabled`.

    ``client_secret`` is encrypted at rest via :class:`EncryptedCharField`
    using ``FIELD_ENCRYPTION_KEY``.
    """

    enabled = BooleanField(default=False)
    provider_name = CharField(max_length=MAX_NAME_LEN, blank=True, default="SSO")
    # Issuer URLs run long (e.g. Authentik's /application/o/<slug>/).
    server_url = URLField(max_length=OIDC_URL_MAX_LENGTH, blank=True, default="")
    client_id = CharField(max_length=MAX_NAME_LEN, blank=True, default="")
    client_secret = EncryptedCharField()
    scope = CharField(
        max_length=MAX_NAME_LEN, blank=True, default="openid profile email"
    )
    pkce = BooleanField(default=True)
    token_auth_method = CharField(max_length=MAX_NAME_LEN, blank=True, default="")
    fetch_userinfo = BooleanField(default=True)
    username_claim = CharField(
        max_length=MAX_NAME_LEN, blank=True, default="preferred_username"
    )
    create_users = BooleanField(default=True)
    link_by_email = BooleanField(default=False)
    sync_groups = BooleanField(default=False)
    groups_claim = CharField(max_length=MAX_NAME_LEN, blank=True, default="groups")
    admin_group = CharField(max_length=MAX_NAME_LEN, blank=True, default="")
    rp_initiated_logout = BooleanField(default=False)

    @override
    def save(self, *args, **kwargs):
        """Enforce singleton: always use pk=1."""
        self.pk = 1
        super().save(*args, **kwargs)

    class Meta(BaseModel.Meta):
        """Constraints."""

        verbose_name_plural = "OIDCSettings"


class ThrottleSettings(BaseModel):
    """
    Singleton DRF rate-limit configuration.

    Each field is a positive integer rate in requests per minute (or
    per hour for ``reset_password``). ``0`` disables the limit for that
    scope. Read at request time by the DB-aware throttle classes in
    :mod:`codex.throttling` — admin edits take effect on the next
    request without a restart.
    """

    anon = PositiveSmallIntegerField(default=0)
    user = PositiveSmallIntegerField(default=0)
    opds = PositiveSmallIntegerField(default=0)
    opensearch = PositiveSmallIntegerField(default=0)
    reset_password = PositiveSmallIntegerField(default=5)

    @override
    def save(self, *args, **kwargs):
        """Enforce singleton: always use pk=1."""
        self.pk = 1
        super().save(*args, **kwargs)

    class Meta(BaseModel.Meta):
        """Constraints."""

        verbose_name_plural = "ThrottleSettings"


class SettingsDefaults(BaseModel):
    """
    Singleton site-wide defaults for new browser and reader settings rows.

    Copied into a settings row when the row is created (a new anonymous
    session, a user's first row, an OPDS row for ``top_collection`` only)
    and again on an explicit browser or reader reset. Existing rows are
    never rewritten here; the admin opts in to a catch-up per Save.

    ``table_columns`` is the exception: it is never seeded into a row. The
    SPA falls back to it per collection at read time, so a visitor who
    customized one collection still follows the site default for the rest.

    Field defaults are the factory values: the ``SettingsBrowser``,
    ``SettingsBrowserShow`` and ``SettingsBrowserFilters`` field defaults and
    ``READER_DEFAULTS``, which ``tests/test_settings_defaults.py`` pins them
    to. ``order_by`` is ``""``, the automatic per-collection sort, not the
    ``sort_name`` the frontend ``BROWSER_DEFAULTS`` dump starts from.
    """

    # Browser
    top_collection = CharField(
        max_length=32,
        choices=tuple(BROWSER_TOP_COLLECTION_CHOICES.items()),
        default="publishers",
    )
    show_publishers = BooleanField(default=True)
    show_imprints = BooleanField(default=False)
    show_series = BooleanField(default=True)
    show_volumes = BooleanField(default=False)
    order_by = CharField(
        max_length=32,
        choices=tuple(SETTINGS_DEFAULTS_ORDER_BY_CHOICES.items()),
        default="",
        blank=True,
    )
    order_reverse = BooleanField(default=False)
    view_mode = CharField(
        max_length=8,
        choices=tuple(BROWSER_VIEW_MODE_CHOICES.items()),
        default="cover",
    )
    twenty_four_hour_time = BooleanField(default=False)
    always_show_filename = BooleanField(default=False)
    read_state = CharField(
        max_length=16,
        choices=tuple(BROWSER_READ_STATE_FILTER_CHOICES.items()),
        default="",
        blank=True,
    )
    table_columns = JSONField(default=dict)

    # Reader
    fit_to = CharField(
        choices=FitToChoices.choices,
        default="W",
        max_length=max_choices_len(FitToChoices),
    )
    reading_direction = CharField(
        choices=ReadingDirectionChoices.choices,
        default="ltr",
        max_length=max_choices_len(ReadingDirectionChoices),
    )
    two_pages = BooleanField(default=False)
    page_transition = BooleanField(default=True)
    cache_book = BooleanField(default=False)

    @override
    def save(self, *args, **kwargs):
        """Enforce singleton: always use pk=1."""
        self.pk = 1
        super().save(*args, **kwargs)

    class Meta(BaseModel.Meta):
        """Constraints."""

        verbose_name_plural = "SettingsDefaults"


class LibrarianStatus(BaseModel):
    """Active Library Tasks."""

    StatusChoices = text_choices_from_map(
        ADMIN_STATUS_TITLES.inverse, "LibrarianStatusChoices"
    )

    status_type = CharField(
        db_index=True,
        max_length=max_choices_len(StatusChoices),
        choices=StatusChoices.choices,
    )
    subtitle = CharField(db_index=True, max_length=MAX_NAME_LEN)
    complete = PositiveSmallIntegerField(null=True, default=None)
    total = PositiveSmallIntegerField(null=True, default=None)
    preactive = DateTimeField(null=True, default=None)
    active = DateTimeField(null=True, default=None)
    # Absolute target timestamps the admin UI counts down to live: ``eta``
    # is the estimated completion of the whole task; ``retry_at`` is when the
    # next online request will be attempted while rate-limited. Both are
    # online-tag-specific today but generic enough to reuse.
    eta = DateTimeField(null=True, default=None)
    retry_at = DateTimeField(null=True, default=None)

    class Meta(BaseModel.Meta):
        """Constraints."""

        unique_together = ("status_type", "subtitle")
        verbose_name_plural = "LibrarianStatuses"
        # The /admin/librarian/status endpoint filters
        # ``preactive IS NOT NULL OR active IS NOT NULL`` and orders by
        # ``preactive, active, pk``. A partial index on the matching rows
        # serves both the filter and the ORDER BY without scanning the
        # historical (both-NULL) rows.
        indexes = (
            Index(
                fields=("preactive", "active"),
                condition=Q(preactive__isnull=False) | Q(active__isnull=False),
                name="codex_libstat_active_idx",
            ),
        )


class Timestamp(BaseModel):
    """
    Keyed singleton holding a last-known ``value`` and an auto-updated ``updated_at``.

    Used by codex-version tracking, janitor last-run marker, and the
    telemeter install UUID + last-send marker. The Stats API key used to
    live here too; it moved to :class:`AdminFlag` (key ``AK``), and from
    there to a hashed stats :class:`codex.models.api_key.UserApiKey`.
    """

    class Choices(TextChoices):
        """Choices for Timestamps."""

        CODEX_VERSION = "VR", _("Codex Version")
        JANITOR = "JA", _("Janitor")
        TELEMETER_SENT = "TS", _("Telemeter Sent")
        FAILED_IMPORTS_SEEN = "FI", _("Failed Imports Seen")
        # Migration 0062 sets it; the librarian re-reads one comic of each
        # volume once, to learn the volumes' start years, then clears it.
        VOLUME_START_YEARS = "VY", _("Volume Start Years")

    key = CharField(
        db_index=True,
        max_length=max_choices_len(Choices),
        choices=Choices.choices,
    )
    value = CharField(max_length=MAX_FIELD_LEN, default="")

    @classmethod
    def touch(cls, choice) -> None:
        """Touch a timestamp."""
        cls.objects.get(key=choice.value).save()

    class Meta(BaseModel.Meta):
        """Constraints."""

        unique_together = ("key",)

    @override
    def __repr__(self) -> str:
        """Print name for choice."""
        return self.Choices(self.key).name
