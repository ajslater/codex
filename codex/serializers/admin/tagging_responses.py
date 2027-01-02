"""
What the tagging views answer with, and the one body no serializer reads.

These describe, for the API schema, what the views build themselves: they
validate and render nothing.

Prompts, snapshots and tag write errors come from a cache that outlives an
upgrade. Keys that an earlier version of Codex did not write are optional.
"""

from enum import StrEnum
from typing import Final

from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    DateTimeField,
    DictField,
    FloatField,
    IntegerField,
    ListField,
)
from rest_framework.serializers import Serializer

from codex.librarian.onlinetag.statuses import (
    ERROR,
    IN_FLIGHT,
    MATCHED,
    NEEDS_REVIEW,
    NO_MATCH,
    QUEUED,
    USER_MATCHED,
    USER_SKIPPED,
    WAITING,
)
from codex.serializers.detail import DetailSerializer

# What one source did with a comic. A queued comic has none of these yet.
_SOURCE_STATUSES: Final = (
    IN_FLIGHT,
    WAITING,
    MATCHED,
    NO_MATCH,
    NEEDS_REVIEW,
    ERROR,
    USER_MATCHED,
    USER_SKIPPED,
)
_COMIC_STATUSES: Final = (
    QUEUED,
    *(status for status in _SOURCE_STATUSES if status != WAITING),
)


class FileCoverStatus(StrEnum):
    """
    Whether a prompt's own comic has a thumb on disk yet.

    Consumed by the review dialog's file-cover thumb
    (``frontend/src/components/online-tag/file-cover-thumb.vue``). Mirrors how
    ``CoverView`` answers the same thumb: a present file is served, a missing
    one is queued with a 202, and a zero-byte one is the cover thread's
    failure marker and a 404 until it is old enough to retry.
    """

    READY = "ready"
    PENDING = "pending"
    FAILED = "failed"


class IdentifierURLInputSerializer(Serializer):
    """A link to a comic, series or other page of an online source."""

    url = CharField()


class IdentifierURLSerializer(Serializer):
    """The identifier that the link names."""

    source = CharField(read_only=True)
    id_type = CharField(read_only=True)
    key = CharField(read_only=True)


class TagWriteQueuedSerializer(DetailSerializer):
    """The write was queued, without the comics of read-only libraries."""

    skipped = IntegerField(read_only=True)


class TagWriteFilenamePreviewSerializer(Serializer):
    """A comic's file name, and the one that the write would give it."""

    old = CharField(read_only=True)
    # Blank if it can't be worked out.
    new = CharField(read_only=True)


class TagWritePreflightSerializer(Serializer):
    """What a tag write would do. The optional keys need a comic to write."""

    total = IntegerField(read_only=True)
    need_conversion = IntegerField(read_only=True)
    delete_original = BooleanField(read_only=True, required=False)
    rename = BooleanField(read_only=True, required=False)
    filename_previews = TagWriteFilenamePreviewSerializer(
        many=True, read_only=True, required=False
    )
    skipped = IntegerField(read_only=True)


class TagWriteErrorSerializer(Serializer):
    """A comic whose tags could not be written."""

    path = CharField(read_only=True)
    error = CharField(read_only=True)
    time = DateTimeField(read_only=True)
    # The comic that already has the file name this one would be given.
    twin_pk = IntegerField(read_only=True, required=False)
    twin_name = CharField(read_only=True, required=False, allow_null=True)


class OnlineTagActiveSerializer(Serializer):
    """The running scan, if there is one."""

    session_id = CharField(read_only=True, allow_null=True)


class OnlineTagResumedSerializer(Serializer):
    """The scan that was queued."""

    session_id = CharField(read_only=True)
    comic_count = IntegerField(read_only=True)


class OnlineTagStartedSerializer(OnlineTagResumedSerializer):
    """The scan that was queued, without the comics of read-only libraries."""

    skipped = IntegerField(read_only=True)


class OnlineTagHeldSerializer(Serializer):
    """The comics whose stored ids a source could not fetch, and the sources."""

    count = IntegerField(read_only=True)
    sources = ListField(child=CharField(), read_only=True)


class OnlineTagBatchSerializer(Serializer):
    """A scan's tally and settings."""

    total = IntegerField(read_only=True)
    completed = IntegerField(read_only=True)
    matched = IntegerField(read_only=True)
    needs_review = IntegerField(read_only=True)
    no_match = IntegerField(read_only=True)
    error = IntegerField(read_only=True)
    queued = IntegerField(read_only=True)
    sources = ListField(child=CharField(), read_only=True)
    match_mode = CharField(read_only=True)
    merge_all_sources = BooleanField(read_only=True)
    eta_epoch = FloatField(read_only=True, allow_null=True)


class OnlineTagSourceSerializer(Serializer):
    """An online source's pace and remaining budget."""

    source = CharField(read_only=True)
    rate_per_minute = IntegerField(read_only=True)
    rate_limited = BooleanField(read_only=True)
    retry_at_epoch = FloatField(read_only=True, allow_null=True)
    sustained_limit = IntegerField(read_only=True, required=False, allow_null=True)
    sustained_remaining = IntegerField(read_only=True, required=False, allow_null=True)
    # "day" or "hour", or blank with no budget to show.
    budget_window = CharField(read_only=True, required=False)


class OnlineTagComicSerializer(Serializer):
    """A comic of the scan, and what each source did with it."""

    pk = IntegerField(read_only=True)
    path = CharField(read_only=True)
    status = ChoiceField(choices=_COMIC_STATUSES, read_only=True)
    source_statuses = DictField(
        child=ChoiceField(choices=_SOURCE_STATUSES), read_only=True
    )


class OnlineTagSnapshotSerializer(Serializer):
    """The running scan, or the last one."""

    session_id = CharField(read_only=True)
    active = BooleanField(read_only=True)
    resumable = BooleanField(read_only=True)
    # Blank unless the scan stopped itself.
    pause_reason = CharField(read_only=True, required=False)
    held = OnlineTagHeldSerializer(read_only=True, required=False)
    batch = OnlineTagBatchSerializer(read_only=True)
    sources = OnlineTagSourceSerializer(many=True, read_only=True)
    # Only the first of a long scan's comics.
    comics = OnlineTagComicSerializer(many=True, read_only=True)
    comic_count = IntegerField(read_only=True)
    shown_count = IntegerField(read_only=True)


class OnlineTagSnapshotResponseSerializer(Serializer):
    """The scan to show, if there is one."""

    snapshot = OnlineTagSnapshotSerializer(read_only=True, allow_null=True)


class OnlineTagCandidateSummarySerializer(Serializer):
    """What an online source says of an issue."""

    series = CharField(read_only=True)
    issue = CharField(read_only=True)
    year = IntegerField(read_only=True, allow_null=True)
    publisher = CharField(read_only=True, allow_null=True)
    cover_url = CharField(read_only=True, allow_null=True)
    cover_url_full = CharField(read_only=True, required=False, allow_null=True)
    alt_series = ListField(child=CharField(), read_only=True, required=False)
    volume = IntegerField(read_only=True, required=False, allow_null=True)
    series_start_year = IntegerField(read_only=True, required=False, allow_null=True)
    series_publisher = CharField(read_only=True, required=False, allow_null=True)
    series_issue_count = IntegerField(read_only=True, required=False, allow_null=True)
    series_type = CharField(read_only=True, required=False, allow_null=True)
    issue_title = CharField(read_only=True, required=False, allow_null=True)
    issue_summary = CharField(read_only=True, required=False, allow_null=True)


class OnlineTagCandidateSerializer(Serializer):
    """An issue that could be the comic, and how well it matches."""

    source = CharField(read_only=True)
    issue_id = IntegerField(read_only=True)
    summary = OnlineTagCandidateSummarySerializer(read_only=True)
    score = FloatField(read_only=True)
    metadata_score = FloatField(read_only=True, required=False, allow_null=True)
    # Null if the covers were not compared.
    cover_score = FloatField(read_only=True, required=False, allow_null=True)
    cover_hash_attempted = BooleanField(read_only=True, required=False)
    cover_alternate = CharField(read_only=True, required=False, allow_null=True)
    url = CharField(read_only=True)
    volume_id = IntegerField(read_only=True, allow_null=True)


class OnlineTagPromptComicSerializer(Serializer):
    """A comic that the answer is for, and the sources that already tagged it."""

    pk = IntegerField(read_only=True)
    path = CharField(read_only=True)
    tagged_by = ListField(child=CharField(), read_only=True, required=False)
    # The issue ids that those sources wrote.
    tagged_ids = DictField(child=IntegerField(), read_only=True, required=False)


class OnlineTagFileCoverSerializer(Serializer):
    """The cover of the comic that the candidates were compared with."""

    pk = IntegerField(read_only=True)
    mtime = IntegerField(read_only=True)
    status = ChoiceField(choices=tuple(FileCoverStatus), read_only=True)


class OnlineTagPromptSerializer(Serializer):
    """A match that an admin has to choose."""

    fingerprint = CharField(read_only=True)
    prompt_version = IntegerField(read_only=True, required=False)
    # The comic that the candidates were compared with: the first of `comics`,
    # which is the one to go by if this is absent.
    pk = IntegerField(read_only=True, required=False)
    path = CharField(read_only=True)
    comics = OnlineTagPromptComicSerializer(many=True, read_only=True, required=False)
    source = CharField(read_only=True)
    candidates = OnlineTagCandidateSerializer(many=True, read_only=True)
    mode = CharField(read_only=True)
    formats = ListField(child=CharField(), read_only=True)
    delete_original = BooleanField(read_only=True)
    rename = BooleanField(read_only=True, required=False)
    source_order = ListField(child=CharField(), read_only=True, required=False)
    merge_all_sources = BooleanField(read_only=True, required=False)
    rematch = BooleanField(read_only=True, required=False)
    # Set when the last answer was for one comic, and the rest are asked again.
    requeued = BooleanField(read_only=True, required=False)
    # Null if the library no longer has the comic.
    file_cover = OnlineTagFileCoverSerializer(read_only=True, allow_null=True)


class OnlineTagPromptsSerializer(Serializer):
    """The matches that an admin has to choose."""

    prompts = OnlineTagPromptSerializer(many=True, read_only=True)
