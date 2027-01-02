"""The standing check of every API response against the schema."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final
from unittest.mock import patch

import pytest
from django.test import Client, SimpleTestCase

from codex.startup import init_admin_flags, init_timestamps
from tests.api_schema import area_of
from tests.api_schema_check import (
    PLUGIN_NAME,
    ResponseCheck,
    Seen,
    unchecked_responses,
    unneeded_entries,
)
from tests.api_schema_exempt import EXEMPT

_URL: Final = "/api/v4/version"
_OPERATION: Final = f"GET {_URL} 200"
_LISTED: Final = EXEMPT["admin"][0]
_NEIGHBOUR: Final = "test_api_schema.py"


class ExemptListTests(SimpleTestCase):
    """The list stays in order, so that an area PR finds all of its entries."""

    def test_entries_are_in_their_area(self) -> None:
        for area, operations in EXEMPT.items():
            assert operations, f"{area} is done: remove it"
            for operation in operations:
                _method, path, _status = operation.split(" ")
                assert area_of(path) == area, operation

    def test_entries_are_sorted_and_unique(self) -> None:
        for operations in EXEMPT.values():
            by_path = sorted(set(operations), key=lambda op: (op.split(" ")[1], op))
            assert list(operations) == by_path


class UnneededEntriesTests(SimpleTestCase):
    """What a full run says about the list."""

    def test_a_mismatch_keeps_its_entry(self) -> None:
        # One response that mismatches is enough, whatever the others did.
        seen = Seen(requested={"a"}, mismatched={"a"})
        assert unneeded_entries(seen, ["a"]) == []

    def test_a_match_and_a_missing_request_do_not(self) -> None:
        seen = Seen(requested={"a", "b"}, mismatched={"b"})
        assert unneeded_entries(seen, ["a", "b", "c"]) == [
            "a: every response matches the schema now",
            "c: no test gets this response",
        ]

    def test_workers_are_merged(self) -> None:
        seen = Seen(requested={"a"})
        other = Seen(requested={"a", "b"}, mismatched={"a"}, partial="why")
        seen.merge(Seen.load(other.dump()))
        assert seen == Seen({"a", "b"}, {"a"}, "why")


@pytest.fixture
def _version_rows(db) -> None:  # noqa: ARG001
    """Make the rows that the version view reads."""
    init_admin_flags()
    init_timestamps()


@pytest.fixture
def check(pytestconfig: pytest.Config) -> ResponseCheck:
    """Return a check of its own, so that planted mismatches are not the run's."""
    return ResponseCheck(pytestconfig)


@pytest.fixture
def response(client: Client, _version_rows) -> Any:
    """Return a response that the schema describes."""
    with unchecked_responses():
        return client.get(_URL)


@pytest.fixture
def planted(response) -> Any:
    """Return a response with a key that the schema does not name."""
    body = response.json()
    response.json = lambda: body | {"extra": "a secret"}
    return response


def test_a_match_is_noted(check, response) -> None:
    """A match passes."""
    check.check(response)
    assert check.seen == Seen(requested={_OPERATION})


def test_a_mismatch_fails(check, planted) -> None:
    """The failure names the operation and the key, and not the value."""
    with pytest.raises(AssertionError) as error:
        check.check(planted)
    message = str(error.value)
    assert message.startswith(f"{_OPERATION} is not as the schema describes it:")
    assert "'extra'" in message
    assert "secret" not in message
    assert check.seen == Seen({_OPERATION}, {_OPERATION})


def test_a_listed_mismatch_passes(check, planted) -> None:
    """The list lets an operation mismatch."""
    method, path, status = _LISTED.split(" ")
    planted.request["REQUEST_METHOD"] = method
    planted.resolver_match = SimpleNamespace(route=path.removeprefix("/"))
    planted.status_code = int(status)
    check.check(planted)
    assert check.seen.mismatched == {_LISTED}


@pytest.mark.usefixtures("_version_rows")
def test_any_client_is_checked(pytestconfig: pytest.Config) -> None:
    """A client that a test makes for itself is checked too."""
    plugin = pytestconfig.pluginmanager.get_plugin(PLUGIN_NAME)
    assert isinstance(plugin, ResponseCheck)
    with patch.object(plugin, "check") as noted:
        response = Client().get(_URL)
    noted.assert_called_once_with(response)


class FullRunTests(SimpleTestCase):
    """A partial run is told from a full one by what it collected."""

    @staticmethod
    def _partial(files: int, *, deselected: int = 0, collectonly: bool = False) -> str:
        """Collect ``files`` of a suite that is this module and the one beside it."""
        ini = {"testpaths": ["."], "python_files": [Path(__file__).name, _NEIGHBOUR]}
        root = Path(__file__).parent
        config: Any = SimpleNamespace(
            getini=ini.__getitem__,
            option=SimpleNamespace(collectonly=collectonly),
            rootpath=root,
        )
        paths = [Path(__file__), root / _NEIGHBOUR][:files]
        session: Any = SimpleNamespace(
            items=[SimpleNamespace(path=path) for path in paths]
        )
        check = ResponseCheck(config)
        check.pytest_deselected(session.items[:deselected])
        check.pytest_collection_finish(session)
        return check.seen.partial

    def test_full(self) -> None:
        assert not self._partial(2)

    def test_partial(self) -> None:
        assert self._partial(1) == "it left out 1 test files"
        assert self._partial(2, deselected=1) == "it left out 1 tests"
        assert self._partial(2, collectonly=True) == "it only collected"
