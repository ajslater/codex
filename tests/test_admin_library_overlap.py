"""
Adding a library that overlaps an existing one, through a symlink.

A library stored at a symlink and a new path given as the folder the link
points to name the same files. If the overlap check compares the paths as
written, it accepts the new library and every comic is imported twice. The
README tells admins who move their comics to leave a symlink at the old
library path, and the admin folder picker returns real paths, so this is
the easy way to get there.
"""

import json
import shutil
from http import HTTPStatus
from pathlib import Path
from typing import Final, override

from django.contrib.auth.models import User
from django.test import Client, TestCase

from codex.models import Library
from tests.tmp_dirs import tmp_dir

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_URL: Final = "/api/v4/admin/libraries"
_PARENT: Final = "Parent of existing library path"
_CHILD: Final = "Child of existing library path"

# Resolved so the real folder is real on macOS too, where /tmp is a link.
_ROOT: Final = tmp_dir("codex.tests.library_overlap").resolve()
_REAL: Final = _ROOT / "mnt" / "new" / "comics"
_REAL_CHILD: Final = _REAL / "series"
# An explicit link, so Linux exercises this too.
_LINK: Final = _ROOT / "srv" / "comics"


class LibraryOverlapSymlinkTestCase(TestCase):
    """The overlap check compares the folders paths lead to."""

    @override
    def setUp(self) -> None:
        """Make a real folder and a link to it from a separate parent."""
        _REAL_CHILD.mkdir(parents=True)
        _LINK.parent.mkdir(parents=True)
        _LINK.symlink_to(_REAL, target_is_directory=True)
        admin = User.objects.create_user(
            username="admin", password=_TEST_PASSWORD, is_staff=True
        )
        self.client = Client()
        self.client.force_login(admin)

    @override
    def tearDown(self) -> None:
        """Remove the folders."""
        shutil.rmtree(_ROOT, ignore_errors=True)

    def _assert_refused(self, path: Path, reason: str) -> None:
        """POST a new library at ``path`` and expect ``reason``, with no row."""
        before = Library.objects.count()
        attributes = {
            "path": str(path),
            "events": True,
            "poll": True,
            "pollEvery": "01:00:00",
            "groups": [],
        }
        body = {"data": {"type": "libraries", "attributes": attributes}}
        response = self.client.post(
            _URL, data=json.dumps(body), content_type="application/json"
        )
        assert response.status_code == HTTPStatus.BAD_REQUEST, response.content
        assert response.json()["errors"]["path"] == [reason], response.content
        assert Library.objects.count() == before

    def test_real_folder_of_a_linked_library(self) -> None:
        """The same folder is refused; the parent check comes first."""
        Library.objects.create(path=str(_LINK))
        self._assert_refused(_REAL, _PARENT)

    def test_child_of_a_linked_library(self) -> None:
        """A real folder inside a linked library is refused."""
        Library.objects.create(path=str(_LINK))
        self._assert_refused(_REAL_CHILD, _CHILD)

    def test_parent_of_a_linked_library(self) -> None:
        """A real folder above a linked library is refused."""
        Library.objects.create(path=str(_LINK))
        self._assert_refused(_REAL.parent, _PARENT)

    def test_link_to_a_real_library(self) -> None:
        """The mirror: a library at the real folder, new paths through the link."""
        Library.objects.create(path=str(_REAL))
        self._assert_refused(_LINK, _PARENT)
        self._assert_refused(_LINK / _REAL_CHILD.name, _CHILD)
