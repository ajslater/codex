"""Migration 0064 respells the Metron reading lists an older comicbox stored."""

from typing import Any, Final, override

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

_BEFORE: Final = [("codex", "0063_half_issue_numbers")]
_AFTER: Final = [("codex", "0064_metron_list_vocabulary")]
_METRON_LIST: Final = "metron_list"
_FULL_NAME: Final = "comic book reading orders"
_ENTRY: Final = {"series": {"name": "Crimson Tide"}}


def _latest() -> list[tuple[str, str]]:
    """Return the codex migration the rest of the suite expects."""
    return MigrationExecutor(connection).loader.graph.leaf_nodes("codex")


def _migrate(target):
    """Migrate to ``target`` and return the app registry at that state."""
    MigrationExecutor(connection).migrate(target)
    return MigrationExecutor(connection).loader.project_state(target).apps


def _objects(apps, name: str) -> Any:
    return apps.get_model("codex", name).objects


def _document(curator: str, *entry_types: str) -> dict[str, Any]:
    """Build a list as comicbox fetched it: one entry per type, "" for none."""
    entries = []
    for issue, entry_type in enumerate(entry_types, 1):
        entry: dict[str, Any] = {**_ENTRY, "issue": {"name": str(issue)}}
        if entry_type:
            entry["entry_type"] = entry_type
        entries.append(entry)
    return {
        "name": "Crimson Tide",
        "entries": entries,
        "sources": [{"kind": "metron", "key": "1", "curator": curator}],
    }


def _rows(apps) -> list[tuple]:
    """Return every source's curator, document and stamp, in a fixed order."""
    fields = ("pk", "attribution_source", "document", "updated_at")
    return list(_objects(apps, "ReadingListSource").order_by("pk").values_list(*fields))


class MetronListVocabularyMigrationTests(TransactionTestCase):
    """Rows comicbox 5.9.1 wrote come out as a 5.9.2 fetch would write them."""

    @override
    def setUp(self) -> None:
        self.addCleanup(_migrate, _latest())
        self.apps = _migrate(_BEFORE)  # pyright: ignore[reportUninitializedInstanceVariable]
        self.reading_list = _objects(self.apps, "ReadingList").create(name="Mixed")  # pyright: ignore[reportUninitializedInstanceVariable]
        self.rank = 0  # pyright: ignore[reportUninitializedInstanceVariable]

    def _source(self, kind: str, curator: str, *entry_types: str) -> int:
        self.rank += 1
        return (
            _objects(self.apps, "ReadingListSource")
            .create(
                reading_list=self.reading_list,
                kind=kind,
                ref=str(self.rank),
                rank=self.rank,
                attribution_source=curator,
                document=_document(curator, *entry_types),
            )
            .pk
        )

    def _entry(self, entry_type: str) -> int:
        self.rank += 1
        reference: dict[str, Any] = {**_ENTRY, "issue": {"name": "1"}}
        if entry_type:
            reference["entry_type"] = entry_type
        return (
            _objects(self.apps, "ReadingListEntry")
            .create(
                reading_list=self.reading_list,
                position=self.rank,
                reference=reference,
                entry_type=entry_type,
            )
            .pk
        )

    def _stamps(self, name: str) -> dict[int, Any]:
        return dict(_objects(self.apps, name).values_list("pk", "updated_at"))

    def test_a_metron_source_takes_the_code_and_core(self) -> None:
        pk = self._source(_METRON_LIST, _FULL_NAME, "prologue", "core-issue", "")
        stamps = self._stamps("ReadingListSource")

        source = _objects(_migrate(_AFTER), "ReadingListSource").get(pk=pk)

        assert source.attribution_source == "cbro"
        assert source.document["sources"][0]["curator"] == "cbro"
        assert source.document["entries"] == [
            {**_ENTRY, "issue": {"name": "1"}, "entry_type": "prologue"},
            {**_ENTRY, "issue": {"name": "2"}, "entry_type": "core"},
            {**_ENTRY, "issue": {"name": "3"}},
        ]
        assert source.updated_at > stamps[pk]

    def test_other_sources_are_left_alone(self) -> None:
        sources = {
            # A curator Metron does not list, and a source already respelled.
            self._source(_METRON_LIST, "some reader", "tie-in"): "some reader",
            self._source(_METRON_LIST, "cbro", "core"): "cbro",
            # Only Metron's fetch wrote these values: another kind keeps its own.
            self._source("url", _FULL_NAME, "core-issue"): _FULL_NAME,
        }
        before = _rows(self.apps)

        assert _rows(_migrate(_AFTER)) == before
        assert {pk: curator for pk, curator, _, _ in before} == sources

    def test_core_issue_entries_become_core(self) -> None:
        core = self._entry("core-issue")
        others = {self._entry(entry_type): entry_type for entry_type in ("tie-in", "")}
        stamps = self._stamps("ReadingListEntry")

        entries = _objects(_migrate(_AFTER), "ReadingListEntry")

        entry = entries.get(pk=core)
        assert entry.entry_type == "core"
        assert entry.reference["entry_type"] == "core"
        assert entry.updated_at > stamps[core]
        for pk, entry_type in others.items():
            entry = entries.get(pk=pk)
            assert entry.entry_type == entry_type, pk
            assert entry.reference.get("entry_type", "") == entry_type, pk
            assert entry.updated_at == stamps[pk], pk

    def test_a_document_less_source_is_respelled(self) -> None:
        """A source with no document still takes its curator's code."""
        pk = self._source(_METRON_LIST, "complete marvel reading orders")
        _objects(self.apps, "ReadingListSource").filter(pk=pk).update(document=None)

        source = _objects(_migrate(_AFTER), "ReadingListSource").get(pk=pk)

        assert source.attribution_source == "cmro"
        assert source.document is None
