"""
``codex.run._serve`` ends when granian does, not only on a shutdown signal.

Granian's embedded server finishes its own task when it cannot bind its
address or its worker dies. ``_serve`` used to wait for ``SHUTDOWN_EVENT``
alone, so codex stayed up with nothing listening and no word in the log.
"""

import asyncio
from unittest.mock import AsyncMock, Mock, patch

from django.test import SimpleTestCase

from codex import run

_TIMEOUT = 5


class ServeTestCase(SimpleTestCase):
    """``_serve`` returns for either way its server can end."""

    def _patch_run(self) -> asyncio.Event:
        """Give this test's event loop its own shutdown event, and no watcher."""
        shutdown = asyncio.Event()
        for name, value in (
            ("SHUTDOWN_EVENT", shutdown),
            ("WATCH_FOR_CHANGES", False),
        ):
            patcher = patch.object(run, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return shutdown

    async def test_server_failure_ends_serve(self) -> None:
        """A server that dies by itself is reported, not waited on forever."""
        shutdown = self._patch_run()
        server = Mock()
        server.serve = AsyncMock(side_effect=OSError("Address already in use"))

        served = await asyncio.wait_for(run._serve(server), _TIMEOUT)  # noqa: SLF001

        assert served is False
        server.stop.assert_not_called()
        assert not shutdown.is_set()

    async def test_shutdown_event_stops_server(self) -> None:
        """The shutdown event still stops a healthy server."""
        shutdown = self._patch_run()
        stopped = asyncio.Event()
        server = Mock()
        server.serve = stopped.wait
        server.stop = Mock(side_effect=stopped.set)

        serving = asyncio.create_task(run._serve(server))  # noqa: SLF001
        await asyncio.sleep(0)
        assert not serving.done()
        shutdown.set()
        served = await asyncio.wait_for(serving, _TIMEOUT)

        assert served is True
        server.stop.assert_called_once_with()
