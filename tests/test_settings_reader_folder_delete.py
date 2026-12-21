"""
Deleting a folder takes its reader settings with it.

``SettingsReader.folder`` was ``SET_NULL`` while the other scope FKs
cascade, so a folder delete turned its reader overrides into global-scope
rows. An owner who also had global reader settings hit
``unique_settingsreader_user_global`` (or its session twin) and the delete
failed; an owner without them silently got the folder's settings as their
global ones.
"""

import shutil
from datetime import timedelta
from typing import Final, override

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils import timezone

from codex.models import Folder, Library
from codex.models.settings import SettingsReader
from tests.tmp_dirs import tmp_dir

_TMP_DIR: Final = tmp_dir("codex.tests.settings_reader_folder_delete")
_SESSION_KEY: Final = "folderdeletesessionkey0000000000"
_GLOBAL_FIT_TO: Final = "H"
_FOLDER_FIT_TO: Final = "O"


class SettingsReaderFolderDeleteTests(TestCase):
    """A folder's reader overrides go with it; global rows stay as they were."""

    @override
    def setUp(self) -> None:
        folder_path = _TMP_DIR / "sub"
        folder_path.mkdir(parents=True, exist_ok=True)
        self.library = Library.objects.create(path=str(_TMP_DIR))  # pyright: ignore[reportUninitializedInstanceVariable]
        self.folder = Folder.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            library=self.library, path=str(folder_path), name="sub"
        )
        self.user = User.objects.create_user(username="reader")  # pyright: ignore[reportUninitializedInstanceVariable]
        self.session = Session.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            session_key=_SESSION_KEY,
            session_data="",
            expire_date=timezone.now() + timedelta(days=1),
        )

    @override
    def tearDown(self) -> None:
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    def _seed(self, owner: dict, *, with_global: bool) -> SettingsReader | None:
        """Give the owner a folder override and, optionally, global settings."""
        SettingsReader.objects.create(
            **owner, folder=self.folder, fit_to=_FOLDER_FIT_TO
        )
        if not with_global:
            return None
        return SettingsReader.objects.create(**owner, fit_to=_GLOBAL_FIT_TO)

    @staticmethod
    def _assert_only_global_left(owner: dict, global_row: SettingsReader) -> None:
        rows = tuple(SettingsReader.objects.filter(**owner))
        assert rows == (global_row,), rows
        assert rows[0].folder_id is None
        assert rows[0].fit_to == _GLOBAL_FIT_TO

    def _assert_delete_keeps_global(self, owner: dict) -> None:
        global_row = self._seed(owner, with_global=True)
        assert global_row
        self.folder.delete()
        self._assert_only_global_left(owner, global_row)

    def _assert_delete_leaves_no_global(self, owner: dict) -> None:
        self._seed(owner, with_global=False)
        self.folder.delete()
        assert not SettingsReader.objects.filter(**owner).exists()

    def test_user_folder_delete_keeps_global(self) -> None:
        """The delete succeeds and the user's global row is untouched."""
        self._assert_delete_keeps_global({"user": self.user})

    def test_session_folder_delete_keeps_global(self) -> None:
        """The same holds for a session's rows."""
        self._assert_delete_keeps_global({"session": self.session})

    def test_user_folder_override_does_not_become_global(self) -> None:
        """A user with no global row does not inherit the folder's."""
        self._assert_delete_leaves_no_global({"user": self.user})

    def test_session_folder_override_does_not_become_global(self) -> None:
        """Nor does a session."""
        self._assert_delete_leaves_no_global({"session": self.session})

    def test_library_delete_keeps_global(self) -> None:
        """Deleting the library reaches the folder rows through its folders."""
        owner = {"user": self.user}
        global_row = self._seed(owner, with_global=True)
        assert global_row
        self.library.delete()
        self._assert_only_global_left(owner, global_row)
