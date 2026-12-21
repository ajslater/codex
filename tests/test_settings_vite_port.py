"""
``VITE_PORT`` moves the Vite dev server off 5173.

django-vite renders the port into every dev ``<script src=...>`` and the
CSP names it, so a second dev stack can run beside a first one only if
both Django and Vite read the same port. A value that is not a port must
stop startup with the variable named, not fail later as a bind error.
"""

from typing import Final

import pytest
from django.core.exceptions import ImproperlyConfigured

from codex.settings import port_env

_NAME: Final = "VITE_PORT"
_DEFAULT: Final = 5173


@pytest.mark.parametrize("value", [None, "", "  "])
def test_unset_or_empty_is_the_default(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    """No value keeps the port Vite and django-vite default to."""
    if value is None:
        monkeypatch.delenv(_NAME, raising=False)
    else:
        monkeypatch.setenv(_NAME, value)
    assert port_env(_NAME, _DEFAULT) == _DEFAULT


@pytest.mark.parametrize(("value", "port"), [("5174", 5174), (" 1 ", 1)])
def test_a_port_number_overrides(
    monkeypatch: pytest.MonkeyPatch, value: str, port: int
) -> None:
    """The environment's port wins over the default."""
    monkeypatch.setenv(_NAME, value)
    assert port_env(_NAME, _DEFAULT) == port


@pytest.mark.parametrize("value", ["abc", "51x4", "-5174", "+5174", "0", "65536"])
def test_anything_else_is_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """A non-port stops startup, naming the variable and the bad value."""
    monkeypatch.setenv(_NAME, value)
    with pytest.raises(ImproperlyConfigured) as excinfo:
        port_env(_NAME, _DEFAULT)
    message = str(excinfo.value)
    assert message.startswith(f"{_NAME} must be a port number from 1 to 65535")
    assert repr(value) in message
