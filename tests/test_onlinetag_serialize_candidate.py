"""
``serialize_candidate`` carries what the match dialog needs to choose.

Two candidates can read identically — same series, issue and year — and
differ only in what the matcher blended their scores from. The reporter
of #854 hit exactly that: 92% and 84% with nothing on screen to tell
them apart.

The prompt endpoint tests seed prompts straight into the cache, so they
only prove camelCase passthrough of whatever dict is stored. These run
the serializer against real comicbox objects.
"""

from types import MappingProxyType, SimpleNamespace
from typing import Final

from comicbox.formats.base.online.profile import Candidate, CandidateSummary
from django.test import SimpleTestCase

from codex.librarian.onlinetag.session_cache import PROMPT_VERSION
from codex.librarian.onlinetag.session_state import serialize_candidate

_PROMPT_VERSION_AT_WRITING: Final = 2
_COVER_URL: Final = "https://static.metron.cloud/media/issue/x.jpg"
_COVER_URL_FULL: Final = "https://comicvine.gamespot.com/a/uploads/original/1/2/3.jpg"
_METADATA_SCORE: Final = 1.0
_COVER_SCORE: Final = 0.6
_COVER_ALTERNATE: Final = "page 2"
_VOLUME: Final = 2
_DETAIL: Final = MappingProxyType(
    {
        "series_start_year": 2016,
        "series_publisher": "DX Comics",
        "series_issue_count": 85,
        "series_type": "Ongoing Series",
        "issue_title": "I Am Gravelton, Part One",
        "issue_summary": "A new hero arrives.",
    }
)


def _summary(
    *,
    cover_url: str = _COVER_URL,
    volume: int | None = None,
    cover_url_full: str | None = None,
) -> CandidateSummary:
    return CandidateSummary(
        series="Fight Club 3",
        issue="1",
        year=2019,
        publisher="Dark Pony",
        page_count=32,
        cover_url=cover_url,
        variant_label=None,
        volume=volume,
        cover_url_full=cover_url_full,
    )


def _candidate(
    summary: CandidateSummary,
    *,
    score: float = 0.92,
    metadata_score: float = 0.0,
    cover_score: float | None = None,
    cover_hash_attempted: bool = False,
    cover_alternate: str | None = None,
) -> Candidate:
    return Candidate(
        source="metron",
        issue_id=7,
        summary=summary,
        score=score,
        url="https://metron.cloud/issue/7",
        metadata_score=metadata_score,
        cover_score=cover_score,
        cover_hash_attempted=cover_hash_attempted,
        cover_alternate=cover_alternate,
    )


class SerializeCandidateTests(SimpleTestCase):
    """The display fields survive the trip to the dialog."""

    def test_score_components_are_carried(self) -> None:
        """The whole point: say what separated two identical-looking rows."""
        candidate = _candidate(
            _summary(),
            metadata_score=_METADATA_SCORE,
            cover_score=_COVER_SCORE,
            cover_hash_attempted=True,
        )

        data = serialize_candidate(candidate)

        assert data["metadata_score"] == _METADATA_SCORE
        assert data["cover_score"] == _COVER_SCORE
        assert data["cover_hash_attempted"] is True

    def test_an_uncompared_cover_is_distinguishable(self) -> None:
        """
        A missing cover score has two meanings.

        No usable image, or outside the top few the matcher pays to
        hash. The attempted flag is what tells them apart.
        """
        candidate = _candidate(_summary(), metadata_score=_METADATA_SCORE)

        data = serialize_candidate(candidate)

        assert data["cover_score"] is None
        assert data["cover_hash_attempted"] is False

    def test_a_second_look_names_what_the_cover_score_compares(self) -> None:
        """
        Comicbox 5.10 may score a cover on other images than the two shown.

        The dialog puts the comic's first page beside the candidate's main
        cover, so a score taken from page 2 or a variant cover has to say so.
        """
        candidate = _candidate(
            _summary(),
            metadata_score=_METADATA_SCORE,
            cover_score=_COVER_SCORE,
            cover_hash_attempted=True,
            cover_alternate=_COVER_ALTERNATE,
        )

        assert serialize_candidate(candidate)["cover_alternate"] == _COVER_ALTERNATE

    def test_a_first_look_cover_score_names_no_alternate(self) -> None:
        """None means the first page against the main cover, the usual case."""
        candidate = _candidate(_summary(), cover_score=_COVER_SCORE)

        assert serialize_candidate(candidate)["cover_alternate"] is None

    def test_the_alternate_is_stored_as_a_plain_str(self) -> None:
        """A library's str subclass must not ride into the tagging cache either."""

        class _LibraryStr(str):
            __slots__ = ()

        candidate = _candidate(
            _summary(), cover_alternate=_LibraryStr(_COVER_ALTERNATE)
        )

        data = serialize_candidate(candidate)

        assert type(data["cover_alternate"]) is str
        assert data["cover_alternate"] == _COVER_ALTERNATE

    def test_scores_are_stored_as_plain_floats(self) -> None:
        """
        A library's float subclass must not ride into the tagging cache.

        comicbox 5.2 scored covers as ``numpy.float64``; prompts pickled
        with those could not be read back once numpy was dropped.
        """

        class _LibraryFloat(float):
            pass

        candidate = _candidate(
            _summary(),
            score=_LibraryFloat(0.92),
            metadata_score=_LibraryFloat(_METADATA_SCORE),
            cover_score=_LibraryFloat(_COVER_SCORE),
        )

        data = serialize_candidate(candidate)

        for key in ("score", "metadata_score", "cover_score"):
            assert type(data[key]) is float, key

    def test_the_volume_ordinal_is_carried(self) -> None:
        """Metron's issue rows carry one; Comic Vine's search rows do not."""
        with_volume = serialize_candidate(_candidate(_summary(volume=_VOLUME)))
        assert with_volume["summary"]["volume"] == _VOLUME
        assert serialize_candidate(_candidate(_summary()))["summary"]["volume"] is None

    def test_the_cover_url_is_passed_through_unchanged(self) -> None:
        """The browser loads it directly, so nothing may rewrite it."""
        url = "https://comicvine.gamespot.com/a/uploads/scale_avatar/1/2/3.jpg"
        data = serialize_candidate(_candidate(_summary(cover_url=url)))

        assert data["summary"]["cover_url"] == url

    def test_the_full_size_cover_is_carried(self) -> None:
        """The hover has nothing to show without it."""
        data = serialize_candidate(_candidate(_summary(cover_url_full=_COVER_URL_FULL)))

        assert data["summary"]["cover_url_full"] == _COVER_URL_FULL

    def test_a_source_with_no_larger_tier_carries_none(self) -> None:
        """
        Absent is the whole gate for the hover affordance.

        comicbox owns the "genuinely larger" guarantee, so codex must
        pass the field through untouched rather than falling back to
        ``cover_url``.
        """
        data = serialize_candidate(_candidate(_summary()))

        assert data["summary"]["cover_url_full"] is None

    def test_missing_attributes_do_not_raise(self) -> None:
        """An older comicbox must degrade to blank fields, not an exception."""

        class _Bare:
            source = "comicvine"
            issue_id = 1
            score = 0.5
            summary = object()

        data = serialize_candidate(_Bare())

        assert data["summary"]["series"] == ""
        assert data["summary"]["cover_url_full"] is None
        assert data["metadata_score"] is None
        assert data["cover_score"] is None
        assert data["cover_hash_attempted"] is False
        assert data["cover_alternate"] is None
        assert data["volume_id"] is None
        for key in _DETAIL:
            assert data["summary"][key] is None, key

    def test_what_tells_identical_titles_apart_is_carried(self) -> None:
        """
        Near-identical covers and titles differ in these.

        The summary is a stand-in because the pinned comicbox predates
        the fields; the serializer reads them by name either way.
        """
        summary = SimpleNamespace(series="Burrowman", issue="1", year=2016, **_DETAIL)
        candidate = SimpleNamespace(
            source="comicvine", issue_id=1, score=0.5, summary=summary
        )

        data = serialize_candidate(candidate)

        for key, value in _DETAIL.items():
            assert data["summary"][key] == value, key

    def test_display_fields_do_not_bump_the_prompt_version(self) -> None:
        """
        Bumping it discards every pending prompt a user has queued.

        It gates the fingerprint scheme, not the payload shape.
        """
        assert PROMPT_VERSION == _PROMPT_VERSION_AT_WRITING
