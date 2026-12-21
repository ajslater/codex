"""
The dev page loads Vite's scripts from the host the browser used for the page.

No single name for the dev machine works in every browser. A browser that
macOS denies Local Network access cannot look up the machine's ``.local``
name, and ``localhost`` on a phone is the phone. The host in the page's own
address is one the browser has already reached, so the page names Vite there.
"""

from collections.abc import Iterator
from typing import Final

import pytest
from django.test import Client, RequestFactory, override_settings

from codex.views.frontend import vite_dev_server

_PAGE_PORT: Final = 9810
_VITE_PORT: Final = 5174


@pytest.fixture(autouse=True)
def _dev_stack() -> Iterator[None]:
    """Give a dev stack with no fixed Vite host."""
    with override_settings(
        VITE_HMR=True, VITE_HOST="", VITE_PORT=_VITE_PORT, STATIC_URL="/static/"
    ):
        yield


@pytest.mark.parametrize(
    ("page_host", "vite_host"),
    [
        (f"localhost:{_PAGE_PORT}", "localhost"),
        (f"box.local:{_PAGE_PORT}", "box.local"),
        (f"Box.Example.COM:{_PAGE_PORT}", "box.example.com"),
        (f"192.168.0.21:{_PAGE_PORT}", "192.168.0.21"),
        (f"[::1]:{_PAGE_PORT}", "[::1]"),
        ("box.local", "box.local"),
    ],
)
def test_vite_is_named_at_the_pages_host(page_host: str, vite_host: str) -> None:
    """Whatever host reached the page reaches Vite, on Vite's own port."""
    request = RequestFactory().get("/", HTTP_HOST=page_host)
    assert vite_dev_server(request) == f"http://{vite_host}:{_VITE_PORT}/static/"


@override_settings(VITE_HOST="dev.test", STATIC_URL="/codex/static/")
def test_vite_host_names_one_host_for_every_browser() -> None:
    """``VITE_HOST`` wins over the page's host, and the URL prefix is kept."""
    request = RequestFactory().get("/", HTTP_HOST=f"localhost:{_PAGE_PORT}")
    assert vite_dev_server(request) == f"http://dev.test:{_VITE_PORT}/codex/static/"


@pytest.mark.django_db
def test_dev_page_loads_both_scripts_from_the_pages_host(client: Client) -> None:
    """The HMR client and the app entry both come from the page's host."""
    response = client.get("/", HTTP_HOST=f"box.local:{_PAGE_PORT}")
    page = response.content.decode()
    base = f"http://box.local:{_VITE_PORT}/static/"
    assert f'src="{base}@vite/client"' in page
    assert f'src="{base}src/main.js"' in page
    assert page.count('<script type="module"') == 2  # noqa: PLR2004
