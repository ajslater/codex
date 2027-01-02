"""Shared pytest fixtures for the Codex test suite."""

from unittest.mock import patch

import pytest
from rest_registration.settings import registration_settings

from tests.api_schema_check import PLUGIN_NAME, ResponseCheck


def pytest_configure(config):
    """Register the check of API responses against the schema."""
    config.pluginmanager.register(ResponseCheck(config), PLUGIN_NAME)


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    """
    Stop the librarian/broadcast queues from hanging interpreter shutdown.

    ``LIBRARIAN_QUEUE`` and ``BROADCAST_QUEUE`` are module-level
    ``multiprocessing.Queue`` singletons. Tests put tasks on them (status
    updates, cover jobs, websocket broadcasts) but no librarian process is
    running under pytest to drain the pipe, so the queue's hidden daemon
    *feeder* thread blocks once the OS pipe buffer fills. At exit
    multiprocessing's ``atexit`` finalizer ``join()``s that feeder thread
    (``Queue._finalize_join``) and waits forever — pytest reports success,
    then the process hangs and CI never advances.

    ``cancel_join_thread()`` cancels that join so the buffered (and, in
    tests, unwanted) items are dropped and the process exits cleanly. Only
    the real librarian daemon consumes these queues, and it doesn't run
    here, so discarding the leftovers is correct.
    """
    from codex.librarian.mp_queue import LIBRARIAN_QUEUE
    from codex.websockets.mp_queue import BROADCAST_QUEUE

    for queue in (LIBRARIAN_QUEUE, BROADCAST_QUEUE):
        queue.cancel_join_thread()


@pytest.fixture(scope="session", autouse=True)
def _check_api_responses(request):
    """
    Check every API response that a test receives against the schema.

    For the session, since ``setUpClass`` makes requests too.
    """
    with request.config.pluginmanager.get_plugin(PLUGIN_NAME).watch():
        yield


@pytest.fixture(autouse=True)
def _reset_registration_settings():
    """
    Reset rest-registration's runtime settings around every test.

    ``patch_registration_setting()`` (see
    :mod:`codex.startup.registration`) swaps a fresh override dict into
    ``registration_settings`` to flip the verification / reset-password
    flows on or off at runtime. That override lives on the in-process
    settings singleton, so it outlives a Django ``TestCase`` transaction
    rollback: a test that enables the email flow would otherwise leave it
    on for every later test, breaking the ones that assert the disabled
    default 404s.

    ``reset_user_settings`` + ``reset_attr_cache`` drop the override and
    the cached attrs so each test re-reads the configured
    ``REST_REGISTRATION`` baseline — the same reset rest-registration's
    own ``setting_changed`` handler performs for ``@override_settings``.
    """
    registration_settings.reset_user_settings()
    registration_settings.reset_attr_cache()
    yield
    registration_settings.reset_user_settings()
    registration_settings.reset_attr_cache()


@pytest.fixture(autouse=True)
def _reset_tagwrite_pending():
    """
    Forget announced tag writes and drop the queued grace around every test.

    No scribe runs under pytest, so every tag write a test queues stays
    counted as queued in :mod:`codex.librarian.scribe.tagwrite_pending`. A
    later read of the same comic (an answer applied after a scan, two answers
    in a row) would wait the full grace for a write that never starts, and
    the record would outlive the test. Tests of the grace itself patch it
    back.
    """
    from codex.librarian.scribe import tagwrite_pending

    tagwrite_pending.clear()
    with patch.object(tagwrite_pending, "QUEUED_GRACE", 0.0):
        yield
    tagwrite_pending.clear()
