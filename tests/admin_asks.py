"""Ask the admin API something, as an admin."""

import json
from datetime import UTC, datetime
from typing import Any, Final
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import TestCase

from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.startup import init_admin_flags, init_settings_defaults, init_timestamps

ADMIN_ROOT: Final = "/api/v4/admin"
OK: Final = 200
CREATED: Final = 201
ACCEPTED: Final = 202
NO_CONTENT: Final = 204
BAD_REQUEST: Final = 400
FORBIDDEN: Final = 403
NOT_FOUND: Final = 404
CONFLICT: Final = 409
NO_PK: Final = 999_999
# A date with a time zone and one without microseconds look different.
WHEN: Final = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
_JSON: Final = "application/json"
_PW: Final = "test-pw-hush-S106"


class AdminAskMixin(TestCase):
    """Ask as an admin, with nothing listening to the librarian's queue."""

    def log_in(self) -> None:
        """Log in an admin."""
        for name in ("default", "tagging"):
            caches[name].clear()
        init_admin_flags()
        init_timestamps()
        init_settings_defaults()
        self.admin = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="admin", password=_PW, is_staff=True
        )
        self.client.force_login(self.admin)
        patcher = patch.object(LIBRARIAN_QUEUE, "put")
        self.put = patcher.start()  # pyright: ignore[reportUninitializedInstanceVariable]
        self.addCleanup(patcher.stop)

    def ask(
        self, method: str, suffix: str, status_code: int = OK, data: Any = None
    ) -> Any:
        """Request something of the admin area."""
        response = self.client.generic(
            method,
            f"{ADMIN_ROOT}{suffix}",
            data="" if data is None else json.dumps(data),
            content_type=_JSON,
        )
        assert response.status_code == status_code, response.status_code
        return response.json() if response.content else None

    def data(self, method: str, suffix: str, status_code: int = OK, **data) -> Any:
        """Return the data of an enveloped answer."""
        return self.ask(method, suffix, status_code, data or None)["data"]

    def save(
        self, suffix: str, resource: str, status_code: int = OK, **attributes
    ) -> Any:
        """Create a JSON:API resource, or change the one that the URL names."""
        name, _, pk = suffix.strip("/").partition("/")
        assert name == resource
        data = {"type": resource, "attributes": attributes}
        if pk:
            data["id"] = pk
        method = "PATCH" if pk else "POST"
        return self.ask(method, suffix, status_code, {"data": data})
