"""
A stored search longer than a request may send is no search.

The search input is capped, but SQLite ignores a column's width, so a row
saved before the cap or restored from a backup can hold any length. A browse
request with no search of its own applies the stored one: two seconds of
parsing for 120,000 characters of junk dates.
"""

from time import process_time
from typing import Final, override
from unittest.mock import patch

from cachalot.api import cachalot_disabled

from codex.models.settings import (
    MAX_SEARCH_LEN,
    ClientChoices,
    SettingsBrowser,
    SettingsBrowserFilters,
    SettingsBrowserLastRoute,
)
from codex.views.opds.saved_views import opds_saved_view
from tests.test_reading_lists import ReadingListFixture

_OK: Final = 200
_LONG: Final = 120_000
_MAX_SECONDS: Final = 0.5
_SETTINGS_URL: Final = "/api/v4/browse/series/settings"
_SAVED_URL: Final = "/api/v4/browse/series/saved-settings"
_TOKENIZER: Final = (
    "codex.views.browser.filters.search.parse._preparse_search_query_cached"
)


def _junk_dates(length: int) -> str:
    """Return a date search of words that are not dates."""
    count = length // len("notadate0 or ")
    return "date:(" + " or ".join(f"notadate{i}" for i in range(count)) + ")"


class StoredSearchLimitTestCase(ReadingListFixture):
    """A guest's settings row holds a search the API would refuse."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.url = f"/api/v4/browse/series/{self.comics[0].series_id}"  # pyright: ignore[reportUninitializedInstanceVariable]
        self.everything = {comic.pk for comic in self.comics}  # pyright: ignore[reportUninitializedInstanceVariable]
        # The first request makes the session's row, and warms what a first
        # request loads.
        self._get(self.url)

    def _get(self, url: str) -> dict:
        with cachalot_disabled():
            response = self.client.get(url)
        assert response.status_code == _OK, response.content
        return response.json()["data"]

    def _row(self) -> SettingsBrowser:
        return SettingsBrowser.objects.get(
            session_id=self.client.session.session_key,
            client=ClientChoices.API,
            name="",
        )

    def _store(self, search: str, **kwargs) -> None:
        """Write past the API, as an older server or a restore did."""
        SettingsBrowser.objects.filter(pk=self._row().pk).update(
            search=search, **kwargs
        )

    def _save_view(self, search: str) -> SettingsBrowser:
        row = self._row()
        view = SettingsBrowser.objects.create(
            session=row.session,
            client=row.client,
            name="Long",
            show=row.show,
            search=search,
        )
        SettingsBrowserFilters.objects.create(browser=view)
        SettingsBrowserLastRoute.objects.create(browser=view)
        return view

    def _browse(self) -> set[int]:
        data = self._get(self.url)
        assert not data["searchError"], data["searchError"]
        return {pk for book in data["books"] for pk in book["ids"]}

    def test_a_long_stored_search_is_quick_and_filters_nothing(self) -> None:
        self._store(_junk_dates(_LONG), order_by="search_score")
        # Once: the request forgets the search, so a second would prove nothing.
        start = process_time()
        found = self._browse()
        seconds = process_time() - start
        assert found == self.everything
        assert seconds < _MAX_SECONDS
        assert self._row().search == ""

    def test_the_limit_is_the_longest_that_filters(self) -> None:
        """One more space is one character too many."""
        search = "issue:1"
        self._store(search.ljust(MAX_SEARCH_LEN))
        assert self._browse() == {self.comics[0].pk}
        assert len(self._row().search) == MAX_SEARCH_LEN
        self._store(search.ljust(MAX_SEARCH_LEN + 1))
        assert self._browse() == self.everything

    def test_no_view_parses_it(self) -> None:
        """Every view that filters comics by the stored settings."""
        for suffix in ("", "/choices", "/choices/characters", "/metadata"):
            with self.subTest(suffix=suffix):
                self._store("issue:1".ljust(MAX_SEARCH_LEN + 1))
                with patch(_TOKENIZER) as tokenizer:
                    self._get(f"{self.url}{suffix}")
                tokenizer.assert_not_called()

    def test_the_settings_show_no_search(self) -> None:
        self._store("x" * (MAX_SEARCH_LEN + 1))
        assert self._get(_SETTINGS_URL)["search"] == ""

    def test_a_saved_view_loads_without_it(self) -> None:
        view = self._save_view("x" * (MAX_SEARCH_LEN + 1))
        settings = self._get(f"{_SAVED_URL}/{view.pk}")["settings"]
        assert settings["search"] == ""

    def test_an_opds_saved_view_links_without_it(self) -> None:
        entry = opds_saved_view(self._save_view("x" * (MAX_SEARCH_LEN + 1)))
        assert "search" not in entry.query
        assert entry.preview_params["search"] == ""

    def test_a_saved_view_at_the_limit_keeps_its_search(self) -> None:
        search = "x" * MAX_SEARCH_LEN
        entry = opds_saved_view(self._save_view(search))
        assert entry.query["search"] == entry.preview_params["search"] == search
