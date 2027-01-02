"""
Check every API response that a test receives against the OpenAPI schema.

``conftest.py`` registers :class:`ResponseCheck`, which wraps Django's test
client for the whole session, so no test has to ask:

* A response that the schema does not describe fails its test on the spot,
  unless ``tests/api_schema_exempt.py`` lists the operation. It lists none.
* A run of the whole suite also fails on any entry of that list that no response
  needed. Some responses of one operation can match while others do not, so only
  the whole suite can tell, and a partial run never judges the list.

Under xdist each worker sends what it saw to the controller, which judges.
"""

from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path
from typing import Any, Final, Self
from unittest.mock import patch

import pytest
from django.test import Client

from tests.api_schema_exempt import EXEMPT

PLUGIN_NAME: Final = "api_schema_check"
_API_PREFIX: Final = "/api/v4/"
# The Swagger page is HTML for people, and leaves itself out of the schema.
_NOT_API: Final = frozenset({"api/v4/"})
_EXEMPT_FILE: Final = "tests/api_schema_exempt.py"
_LISTED: Final = frozenset(chain.from_iterable(EXEMPT.values()))


class _Switch:
    """Whether responses are checked."""

    on = True


@contextmanager
def unchecked_responses() -> Generator[None]:
    """
    Leave the responses to the requests made in this block unchecked.

    Only for a test that mocks the view or swaps the URLconf, so that its
    responses are not codex's.
    """
    with patch.object(_Switch, "on", new=False):
        yield


def _is_from_api(response) -> bool:
    """Return whether an API view answered."""
    if not response.request["PATH_INFO"].startswith(_API_PREFIX):
        return False
    # The web app answers an unknown API URL, with a redirect.
    route = response.resolver_match.route
    return f"/{route}".startswith(_API_PREFIX) and route not in _NOT_API


@dataclass
class Seen:
    """What one process saw."""

    requested: set[str] = field(default_factory=set)
    mismatched: set[str] = field(default_factory=set)
    # Why this was not the whole suite, if it was not.
    partial: str = ""

    def merge(self, other: Self) -> None:
        """Add what another process saw."""
        self.requested |= other.requested
        self.mismatched |= other.mismatched
        self.partial = self.partial or other.partial

    def dump(self) -> dict[str, Any]:
        """Return only what xdist can send."""
        return {
            "requested": sorted(self.requested),
            "mismatched": sorted(self.mismatched),
            "partial": self.partial,
        }

    @classmethod
    def load(cls, data: dict[str, Any]) -> Self:
        """Undo :meth:`dump`."""
        return cls(set(data["requested"]), set(data["mismatched"]), data["partial"])


def unneeded_entries(seen: Seen, listed: Iterable[str] = _LISTED) -> list[str]:
    """Explain each listed operation that no response of a full run needed."""
    return [
        f"{operation}: "
        + (
            "every response matches the schema now"
            if operation in seen.requested
            else "no test gets this response"
        )
        for operation in sorted(set(listed) - seen.mismatched)
    ]


class ResponseCheck:
    """The pytest plugin."""

    def __init__(self, config: pytest.Config) -> None:
        """Start with nothing seen."""
        self._config = config
        self.seen = Seen()
        self._files: set[Path] = set()
        self._deselected = 0
        self._summary: list[str] = []

    def check(self, response) -> None:
        """Note the operation, and fail if it may not mismatch but does."""
        __tracebackhide__ = True
        # Not at the top: it imports Django's settings.
        from tests.api_schema import mismatch, operation_of

        operation = operation_of(response)
        message = mismatch(response)
        self.seen.requested.add(operation)
        if message:
            self.seen.mismatched.add(operation)
            assert operation in _LISTED, message

    @contextmanager
    def watch(self) -> Generator[None]:
        """
        Wrap the one method that every test-client request goes through.

        The schema is generated first, or the first test to make a request
        would have it generated under its own mocks and settings.
        """
        from tests.api_schema import api_schema

        api_schema()
        request_unchecked = Client.request

        def request(client: Client, **request: Any) -> Any:
            __tracebackhide__ = True
            response = request_unchecked(client, **request)
            if _Switch.on and _is_from_api(response):
                self.check(response)
            return response

        with patch.object(Client, "request", request):
            yield

    # Is this the whole suite?

    def pytest_deselected(self, items: list[pytest.Item]) -> None:
        """Count what ``-k``, ``-m``, ``--deselect`` and the like leave out."""
        self._deselected += len(items)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        """Count a module that skips itself as collected."""
        if report.skipped:
            self._files.add(self._config.rootpath / report.nodeid)

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Compare what was collected with the test files on disk."""
        self._files.update(item.path for item in session.items)
        missing = self._test_files() - self._files
        if self._config.option.collectonly:
            self.seen.partial = "it only collected"
        elif missing:
            self.seen.partial = f"it left out {len(missing)} test files"
        elif self._deselected:
            self.seen.partial = f"it left out {self._deselected} tests"

    def _test_files(self) -> set[Path]:
        config = self._config
        return {
            path
            for directory in config.getini("testpaths")
            for pattern in config.getini("python_files")
            for path in (config.rootpath / directory).rglob(pattern)
        }

    # Bring the workers' notes together and judge them.

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node: Any) -> None:
        """Take what an xdist worker saw."""
        sent = getattr(node, "workeroutput", {}).get(PLUGIN_NAME)
        lost = Seen(partial="a worker crashed")
        self.seen.merge(Seen.load(sent) if sent else lost)

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        """Send what was seen to the controller, or judge it there."""
        output: dict[str, Any] | None = getattr(self._config, "workeroutput", None)
        if output is not None:
            output[PLUGIN_NAME] = self.seen.dump()
            return
        if session.exitstatus != pytest.ExitCode.OK:
            # A test that stopped early did not make all its requests.
            self.seen.partial = self.seen.partial or "it failed"
        problems = self._judge()
        if problems and session.exitstatus == pytest.ExitCode.OK:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED

    def _judge(self) -> bool:
        """Write the summary and return whether anything in it is wrong."""
        unlisted = sorted(self.seen.mismatched - _LISTED)
        if unlisted:
            # Their tests failed, unless something caught the failure.
            self._summary += ["Mismatched and not listed:", *unlisted]
        if not _LISTED:
            self._summary.append(f"{_EXEMPT_FILE} lists no operation.")
            return bool(unlisted)
        if self.seen.partial:
            reason = f"this was not a full run that passed: {self.seen.partial}"
            self._summary.append(f"{_EXEMPT_FILE} was not judged, as {reason}.")
            return bool(unlisted)
        unneeded = unneeded_entries(self.seen)
        if unneeded:
            self._summary += [f"Delete these entries of {_EXEMPT_FILE}:", *unneeded]
        else:
            self._summary.append(
                f"All {len(_LISTED)} operations in {_EXEMPT_FILE} still mismatch."
            )
        return bool(unlisted or unneeded)

    @pytest.hookimpl(trylast=True)
    def pytest_terminal_summary(self, terminalreporter: Any) -> None:
        """Say what was judged, below the long coverage report."""
        terminalreporter.section("API schema")
        for line in self._summary:
            terminalreporter.write_line(line)
