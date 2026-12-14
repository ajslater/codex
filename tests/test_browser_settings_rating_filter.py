"""
A community rating filter saves, reads back, and filters comics.

The rating validates to ``Decimal``, which the JSON column could not
write: the save failed behind a logged warning and took every filter in
the request with it. It is stored as the exact string the API sends.
"""

import json
from decimal import Decimal
from typing import Final, override

from django.contrib.auth.models import User
from django.test import Client, TestCase

from codex.models import Comic
from codex.models.settings import SettingsBrowser, SettingsBrowserFilters
from codex.startup import init_admin_flags
from tests.test_reading_list_filter_items import FilterFixture

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_OK: Final = 200
_CREATED: Final = 201
_SETTINGS_URL: Final = "/api/v4/browse/publishers/settings"
_SAVED_URL: Final = "/api/v4/browse/publishers/saved-settings"
_RATING: Final = 4.5
# The API's form of the rating: a two-place decimal string.
_RATING_WIRE: Final = "4.50"
# The filter's "None" choice.
_NULL_CODE: Final = -1


def _patch(client: Client, body: dict) -> dict:
    response = client.patch(
        _SETTINGS_URL, data=json.dumps(body), content_type="application/json"
    )
    assert response.status_code == _OK, response.content
    return response.json()["data"]


class RatingFilterSaveTestCase(TestCase):
    """The settings endpoint keeps a rating filter."""

    @override
    def setUp(self) -> None:
        init_admin_flags()
        self.user = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="rating_filter", password=_TEST_PASSWORD
        )
        self.client = Client()
        self.client.force_login(self.user)

    def _stored(self) -> SettingsBrowserFilters:
        return SettingsBrowserFilters.objects.get(
            browser__user=self.user, browser__name=""
        )

    def test_a_saved_rating_reads_back(self) -> None:
        """The settings give back what the save echoed, None choice too."""
        echoed = _patch(
            self.client,
            {
                "orderBy": "created_at",
                "filters": {"communityRating": [_RATING, _NULL_CODE]},
            },
        )
        response = self.client.get(_SETTINGS_URL)

        assert response.status_code == _OK, response.content
        data = response.json()["data"]
        ratings = data["filters"]["communityRating"]
        assert ratings == echoed["filters"]["communityRating"]
        assert _RATING_WIRE in ratings
        assert data["orderBy"] == "created_at"

    def test_the_other_filters_save_with_it(self) -> None:
        """A filter sent beside the rating is no longer lost with it."""
        _patch(
            self.client, {"filters": {"communityRating": [_RATING], "characters": [7]}}
        )

        stored = self._stored()
        assert stored.community_rating == [_RATING_WIRE]
        assert stored.characters == [7]

    def test_an_unchanged_rating_is_not_rewritten(self) -> None:
        """The stored form equals the next request's, so nothing is written."""
        body = {"filters": {"communityRating": [_RATING]}}
        _patch(self.client, body)
        written = self._stored().updated_at

        _patch(self.client, body)

        assert self._stored().updated_at == written

    def test_a_saved_view_keeps_the_rating(self) -> None:
        """Saving the current settings as a view carries the rating."""
        _patch(self.client, {"filters": {"communityRating": [_RATING]}})
        response = self.client.post(
            _SAVED_URL,
            data=json.dumps({"name": "Top Rated"}),
            content_type="application/json",
        )
        assert response.status_code == _CREATED, response.content
        saved = SettingsBrowser.objects.get(user=self.user, name="Top Rated")

        response = self.client.get(f"{_SAVED_URL}/{saved.pk}")

        assert response.status_code == _OK, response.content
        settings = response.json()["data"]["settings"]
        assert settings["filters"]["communityRating"] == [_RATING_WIRE]


class RatingFilterQueryTestCase(FilterFixture):
    """A stored rating narrows the comics as a sent one does."""

    @override
    def setUp(self) -> None:
        super().setUp()
        rated, *others = self.comics
        Comic.objects.filter(pk=rated.pk).update(community_rating=Decimal("4.5"))
        Comic.objects.filter(pk__in=self.pks(others)).update(
            community_rating=Decimal("3.0")
        )
        self.rated = rated  # pyright: ignore[reportUninitializedInstanceVariable]

    def _listed_from_settings(self) -> set[int]:
        """Browse with no filters sent, so the stored ones apply."""
        params = {"search": "", "page": 1, "topCollection": "series"}
        response = self.client.get("/api/v4/browse/series", params)
        assert response.status_code == _OK, response.content
        return {row["pk"] for row in response.json()["data"]["books"]}

    def test_a_stored_rating_filters_like_a_sent_one(self) -> None:
        _patch(self.client, {"filters": {"communityRating": [_RATING]}})
        stored = self._listed_from_settings()

        sent = self.listed({"communityRating": [_RATING]})

        assert stored == sent == {self.rated.pk}
