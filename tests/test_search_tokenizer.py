"""
A search costs time in proportion to its length, and its length is capped.

The tokenizer looked for closing parens and braces with lazy scans, so a query
that opened many and closed none was rescanned to its end from each one: 57 KB
of ``notes:(`` took over a second and of ``{`` several. Each word given to a
date column was tried in every language dateparser knows. Nothing limited the
length of a search. A guest may search, so these bounds are for anyone.
"""

from collections.abc import Callable
from datetime import date, timedelta
from time import process_time
from typing import Final, override

import pytest
from dateparser import parse as dateparser_parse
from django.db.models import CharField, DateField
from django.test import TestCase
from django.utils import timezone

from codex.models.comic import Comic
from codex.models.settings import SettingsBrowser
from codex.serializers.browser.settings import OPDSSettingsSerializer
from codex.startup import init_admin_flags
from codex.views.browser.filters.search.field.parse import _build_field_query
from codex.views.browser.filters.search.parse import _preparse_search_query_cached

_OK: Final = 200
_FOUND: Final = 302
_BAD_REQUEST: Final = 400
# About the longest query a request line can carry.
_LONG: Final = 57_353
# The fixed code takes about 0.01 s and the old code took 1 s or more.
_MAX_SECONDS: Final = 0.5
_JUNK_DATES: Final = 300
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


@pytest.mark.parametrize("unit", ["notes:( ", "{ ", "{} ", 'a:( "a:(" '])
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
