"""Migration 0063 renumbers the half issues an older comicbox split."""

from datetime import date
from decimal import Decimal
from typing import Final, override

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

_BEFORE: Final = [("codex", "0062_volume_start_year_and_suggested_comic")]
_AFTER: Final = [("codex", "0063_half_issue_numbers")]
_FIELDS: Final = (
    "issue_number",
    "issue_suffix",
    "alternative_issue_number",
    "alternative_issue_suffix",
)

# The issue as tagged: what comicbox 5.7.1 stored, and what 5.8.0 reads.
_CASES: Final = {
    "1/2": ((Decimal(1), "/2"), (Decimal("0.5"), "")),
    "½": ((None, "½"), (Decimal("0.5"), "")),
    "5 1/2": ((Decimal(5), "1/2"), (Decimal("5.5"), "")),
    "5½": ((Decimal(5), "½"), (Decimal("5.5"), "")),
    "0½": ((Decimal(0), "½"), (Decimal("0.5"), "")),
    "1/2 Special": ((Decimal(1), "/2 Special"), (Decimal("0.5"), "Special")),
    "½ AU": ((None, "½ AU"), (Decimal("0.5"), "AU")),
    "-1/2": ((Decimal(-1), "/2"), (Decimal("-0.5"), "")),
    "-½": ((None, "-½"), (Decimal("-0.5"), "")),
    # Other fractions, and issues with no half in them, stay.
    "11/2": ((Decimal(11), "/2"), (Decimal(11), "/2")),
    "1/2/3": ((Decimal(1), "/2/3"), (Decimal(1), "/2/3")),
    "1/23": ((Decimal(1), "/23"), (Decimal(1), "/23")),
    "3/4": ((Decimal(3), "/4"), (Decimal(3), "/4")),
    "1.5½": ((Decimal("1.5"), "½"), (Decimal("1.5"), "½")),
    "#1/2": ((None, "#1/2"), (None, "#1/2")),
    "10a": ((Decimal(10), "a"), (Decimal(10), "a")),
    "7": ((Decimal(7), ""), (Decimal(7), "")),
}


def _latest() -> list[tuple[str, str]]:
    """Return the codex migration the rest of the suite expects."""
    return MigrationExecutor(connection).loader.graph.leaf_nodes("codex")


def _migrate(target):
    """Migrate to ``target`` and return the app registry at that state."""
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    return MigrationExecutor(connection).loader.project_state(target).apps


class HalfIssueMigrationTests(TransactionTestCase):
    """Rows an older comicbox wrote come out as a re-import would write them."""

    @override
    def setUp(self) -> None:
        self.addCleanup(_migrate, _latest())

    def test_half_issues_are_renumbered_and_nothing_else(self) -> None:
        apps = _migrate(_BEFORE)
        library = apps.get_model("codex", "Library").objects.create(path="/comics")
        publisher = apps.get_model("codex", "Publisher").objects.create(name="P")
        imprint = apps.get_model("codex", "Imprint").objects.create(
            name="I", publisher=publisher
        )
        series = apps.get_model("codex", "Series").objects.create(
            name="S", sort_name="s", publisher=publisher, imprint=imprint
        )
        volume = apps.get_model("codex", "Volume").objects.create(
            name=1, publisher=publisher, imprint=imprint, series=series
        )
        comic_model = apps.get_model("codex", "Comic")
        for index, (issue, ((number, suffix), _)) in enumerate(_CASES.items()):
            comic_model.objects.create(
                library=library,
                path=f"/comics/{index}.cbz",
                name=issue,
                publisher=publisher,
                imprint=imprint,
                series=series,
                volume=volume,
                issue_number=number,
                issue_suffix=suffix,
                # The alternative issue is the same parse, on its own columns.
                alternative_issue_number=number,
                alternative_issue_suffix=suffix,
                date=date(2000, 1, 1),
                year=2000,
                size=1,
            )
        stamps = dict(comic_model.objects.values_list("name", "updated_at"))

        comic_model = _migrate(_AFTER).get_model("codex", "Comic")

        rows = comic_model.objects.values_list("name", *_FIELDS, "updated_at")
        assert len(rows) == len(_CASES)
        for name, number, suffix, alt_number, alt_suffix, updated_at in rows:
            old, expected = _CASES[name]
            assert (number, suffix) == expected, name
            assert (alt_number, alt_suffix) == expected, name
            assert (updated_at > stamps[name]) == (old != expected), name
