"""
A search costs time in proportion to its length, and its length is capped.

The tokenizer looked for closing parens and braces with lazy scans, so a query
that opened many and closed none was rescanned to its end from each one: 57 KB
of ``notes:(`` took over a second and of ``{`` several. Each word given to a
date column was tried in every language dateparser knows. Nothing limited the
length of a search. A guest may search, so these bounds are for anyone.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from time import process_time
from typing import Any, Final, override
from unittest.mock import patch

import pytest
from dateparser import parse as dateparser_parse
from django.db.models import CharField, DateField
from django.test import TestCase
from django.utils import timezone

from codex.models.comic import Comic
from codex.models.settings import SettingsBrowser
from codex.serializers.browser.settings import OPDSSettingsSerializer
from codex.startup import init_admin_flags
from codex.views.browser.filters.search.field.column import parse_field
from codex.views.browser.filters.search.field.parse import (
    _build_field_query,
    get_field_query,
)
from codex.views.browser.filters.search.parse import _preparse_search_query_cached
from tests.test_reading_lists import ReadingListFixture

_OK: Final = 200
_FOUND: Final = 302
_BAD_REQUEST: Final = 400
# About the longest query a request line can carry.
_LONG: Final = 57_353
# The fixed code takes about 0.01 s and the old code took 1 s or more.
_MAX_SECONDS: Final = 0.5
_JUNK_DATES: Final = 300
_EXPRESSION: Final = "codex.views.browser.filters.search.field.expression"
_FIELD_PARSE: Final = "codex.views.browser.filters.search.field.parse"
_BROWSE_URL: Final = "/api/v4/browse/publishers"
_OPDS_URL: Final = "/opds/v2.0/publishers"


def _best_time(func: Callable[[], object]) -> float:
    """Return the least CPU time of three runs, which other workers can't inflate."""
    times = []
    for _ in range(3):
        start = process_time()
        func()
        times.append(process_time() - start)
    return min(times)


def _max_search_len() -> int:
    column = SettingsBrowser._meta.get_field("search")
    assert isinstance(column, CharField)
    assert column.max_length
    return column.max_length


def _date_value(exp: str) -> date:
    """Return the one date a date column's expression filters on."""
    q = _build_field_query.__wrapped__(
        "date", DateField, exp, Comic, many_to_many=False
    )
    ((rel, value),) = q.children
    assert rel == "date"
    return value


@pytest.mark.parametrize(
    ("query", "field_tokens", "fts_text"),
    [
        ("batman", {}, '"batman"'),
        ('batman "dark knight"', {}, '"batman" ""dark" "knight""'),
        (
            "series:batman year:>=2016",
            {"and": {("year", ">=2016")}},
            "series:batman",
        ),
        ('name:"Batman (2016)"', {}, "name:Batman (2016)"),
        ("notes:(foo or bar)", {"and": {("notes", "(foo or bar)")}}, ""),
        ('notes:("a (b" or c)', {"and": {("notes", '("a (b" or c)')}}, ""),
        ("{name summary}:batman", {}, "{name summary}:batman"),
        (
            "not publisher:dc and date:2020..2022",
            {"and": {("date", "2020..2022")}},
            "publisher:dc",
        ),
        # Cut at the first closing paren until groups were read quote by quote.
        (
            'series:("Batman (2016)" or "Batman (2011)")',
            {},
            'series:("Batman (2016)" OR "Batman (2011)")',
        ),
    ],
)
def test_tokens(query: str, field_tokens: dict, fts_text: str) -> None:
    """Each query splits into these field tokens and this full-text remainder."""
    result = _preparse_search_query_cached.__wrapped__(query, path_allowed=True)
    assert result == (field_tokens, fts_text, False)


def test_a_group_of_quoted_parens_is_one_field_expression() -> None:
    """The field parser takes the whole group, each quoted name an operand."""
    group = '("Batman (2016)" or "Batman (2011)")'
    tokens, fts_text, had_error = _preparse_search_query_cached.__wrapped__(
        f"notes:{group}", path_allowed=True
    )
    assert (tokens, fts_text, had_error) == ({"and": {("notes", group)}}, "", False)
    q = _build_field_query.__wrapped__(
        "notes", CharField, group, Comic, many_to_many=False
    )
    assert q.connector == "OR"
    assert [value for _, value in q.children] == ["Batman (2016)", "Batman (2011)"]


@pytest.mark.parametrize(
    "unit",
    [
        "notes:( ",
        "{ ",
        "{} ",
        'a:( "a:(" ',
        "a:'b ",
        "a:'b' a:'c",
        'a:""..',
        'a:b.." ',
        "a:b..",
    ],
)
def test_unclosed_groups_tokenize_in_linear_time(unit: str) -> None:
    """A long run of groups that never close is read once, not once per group."""
    text = (unit * (_LONG // len(unit) + 1))[:_LONG]
    seconds = _best_time(
        lambda: _preparse_search_query_cached.__wrapped__(text, path_allowed=True)
    )
    assert seconds < _MAX_SECONDS


@pytest.mark.parametrize(
    ("exp", "expected"),
    [
        ('"August 14, 2015 EST"', date(2015, 8, 14)),
        ("2020-01-05", date(2020, 1, 5)),
    ],
)
def test_dates_parse(exp: str, expected: date) -> None:
    """The forms the search help offers are dates."""
    assert _date_value(exp) == expected


def test_a_bare_year_parses() -> None:
    """A year alone is a day in that year."""
    year = 2020
    assert _date_value(str(year)).year == year


def test_a_relative_date_parses() -> None:
    """An English phrase counts from today."""
    before = timezone.localdate()
    value = _date_value('"2 weeks ago"')
    after = timezone.localdate()
    assert before <= value + timedelta(weeks=2) <= after


def _search_filter(query: str) -> tuple[str, Any]:
    """Return the one lookup and value a whole search of a field filters on."""
    tokens, fts_text, had_error = _preparse_search_query_cached.__wrapped__(
        query, path_allowed=True
    )
    assert (fts_text, had_error) == ("", False)
    ((col, exp),) = tokens["and"]
    rel_class, rel, many_to_many = parse_field(col)
    q = _build_field_query.__wrapped__(
        rel, rel_class, exp, Comic, many_to_many=many_to_many
    )
    ((lookup, value),) = q.children
    return lookup, value


@pytest.mark.parametrize(
    ("query", "lookup", "ago"),
    [
        ('date:"2 weeks ago"', "date", timedelta(weeks=2)),
        ("date:'2 weeks ago'", "date", timedelta(weeks=2)),
        ('date:("2 weeks ago")', "date", timedelta(weeks=2)),
        ('date:"<2 weeks ago"', "date__lt", timedelta(weeks=2)),
        ('date:"in 2 days"', "date", timedelta(days=-2)),
        ('date:"tomorrow"', "date", timedelta(days=-1)),
    ],
)
def test_a_quoted_date_is_one_value(query: str, lookup: str, ago: timedelta) -> None:
    """Its words were dates of their own: the 2 of "2 weeks ago" was February 2nd."""
    before = timezone.localdate()
    found, value = _search_filter(query)
    after = timezone.localdate()
    assert found == lookup
    assert before <= value + ago <= after


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ('date:"August 14, 2015 EST"', ("date", date(2015, 8, 14))),
        ('date:">=July 4, 2013 PST"', ("date__gte", date(2013, 7, 4))),
        ('date:"2020-01-05"', ("date", date(2020, 1, 5))),
        (
            'date:"jan 5 2020".."feb 5 2020"',
            ("date__range", (date(2020, 1, 5), date(2020, 2, 5))),
        ),
        (
            'date:2020-01-05.."feb 5 2020"',
            ("date__range", (date(2020, 1, 5), date(2020, 2, 5))),
        ),
        (
            'date:"jan 5 2020"..2020-02-05',
            ("date__range", (date(2020, 1, 5), date(2020, 2, 5))),
        ),
        (
            "date:2020-01-05..2020-02-05",
            ("date__range", (date(2020, 1, 5), date(2020, 2, 5))),
        ),
    ],
)
def test_quoted_dates_and_ranges(query: str, expected: tuple) -> None:
    """The quotes may go around a whole date, either end of a range, or both."""
    assert _search_filter(query) == expected


def test_the_helps_datetime_examples() -> None:
    """A range of phrases, and single quotes, on a datetime column."""
    start = datetime.now()  # noqa: DTZ005
    lookup, (since, until) = _search_filter('created_at:"3 days ago".."today"')
    this_year = _search_filter("created:'this year'")
    end = datetime.now()  # noqa: DTZ005
    assert lookup == "created_at__range"
    assert start <= since + timedelta(days=3) <= end
    assert start <= until <= end
    assert this_year[0] == "created_at"
    assert start <= this_year[1] <= end


@pytest.mark.parametrize(
    ("query", "field_tokens", "fts_text"),
    [
        ('notes:"foo bar"', {"and": {("notes", "foo bar")}}, ""),
        ('characters:"bruce *yne"', {"and": {("characters", "bruce *yne")}}, ""),
        ("name:'batman'", {}, "name:batman"),
        ("notes:'90s kids", {"and": {("notes", "90s")}}, '"kids"'),
        ("name:o'brien batman", {}, 'name:o\'brien "batman"'),
        ('date:"2020-01-05" batman', {"and": {("date", '"2020-01-05"')}}, '"batman"'),
    ],
)
def test_quotes_on_other_columns(query: str, field_tokens: dict, fts_text: str) -> None:
    """Only a date is one value; quoted words of a text column stay words."""
    result = _preparse_search_query_cached.__wrapped__(query, path_allowed=True)
    assert result == (field_tokens, fts_text, False)


def test_a_relative_date_is_not_cached_for_good() -> None:
    """A server that runs for a week counts "2 weeks ago" from today."""
    days = [datetime(2026, 1, 1), datetime(2026, 1, 8)]  # noqa: DTZ001
    week = 7 * 24 * 60 * 60
    found = []
    with (
        patch(f"{_EXPRESSION}.parse", side_effect=days),
        patch(f"{_FIELD_PARSE}.time", side_effect=[0, 1, week]),
    ):
        for _ in range(3):
            q = get_field_query(
                "date", DateField, '"2 weeks ago"', Comic, many_to_many=False
            )
            found.append(q.children[0][1])
    assert found == [days[0].date(), days[0].date(), days[1].date()]


def test_words_that_are_not_dates_are_cheap() -> None:
    """Junk in a date column is not tried in every language."""
    # The first call loads dateparser's data, once per process.
    dateparser_parse("warm up")
    exp = "(" + " or ".join(f"notadate{i}" for i in range(_JUNK_DATES)) + ")"
    seconds = _best_time(
        lambda: _build_field_query.__wrapped__(
            "date", DateField, exp, Comic, many_to_many=False
        )
    )
    assert seconds < _MAX_SECONDS


def test_the_search_fields_and_the_column_agree() -> None:
    """One limit: the stored column's."""
    fields = OPDSSettingsSerializer().fields
    limit = _max_search_len()
    assert fields["search"].max_length == limit
    assert fields["query"].max_length == limit


class SearchLengthTestCase(TestCase):
    """A guest's search is accepted up to the limit and refused past it."""

    @override
    def setUp(self) -> None:
        init_admin_flags()

    def _assert_capped(self, url: str, param: str, refusal: int) -> None:
        limit = _max_search_len()
        for length, status in ((limit, _OK), (limit + 1, refusal)):
            with self.subTest(length=length):
                response = self.client.get(url, {param: "x" * length})
                assert response.status_code == status, response.content

    def test_search(self) -> None:
        self._assert_capped(_BROWSE_URL, "search", _BAD_REQUEST)

    def test_the_q_alias(self) -> None:
        self._assert_capped(_BROWSE_URL, "q", _BAD_REQUEST)

    def test_the_opds_query(self) -> None:
        """OPDS clients are redirected to the start page instead of given errors."""
        self._assert_capped(_OPDS_URL, "query", _FOUND)


class SearchQuotedDateTestCase(ReadingListFixture):
    """A browse page finds the comics a quoted date names, and only those."""

    def _found(self, search: str) -> set[int]:
        series = self.comics[0].series_id
        response = self.client.get(
            f"/api/v4/browse/series/{series}", {"search": search, "filters": "{}"}
        )
        assert response.status_code == _OK, response.content
        data = response.json()["data"]
        assert not data["searchError"], data["searchError"]
        return {pk for book in data["books"] for pk in book["ids"]}

    def test_quoted_dates(self) -> None:
        today = timezone.localdate()
        recent, old, *others = self.comics
        for comic, days in ((recent, 14), (old, 5 * 365)):
            Comic.objects.filter(pk=comic.pk).update(date=today - timedelta(days=days))
        for comic in others:
            Comic.objects.filter(pk=comic.pk).update(date=today)
        assert self._found('date:"2 weeks ago"') == {recent.pk}
        assert self._found('date:"<3 years ago"') == {old.pk}
        assert self._found('date:"3 weeks ago".."1 week ago"') == {recent.pk}
        everything = {comic.pk for comic in self.comics}
        assert self._found('created_at:"3 days ago".."tomorrow"') == everything
