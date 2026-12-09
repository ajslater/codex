"""
The spelling helper: listing walks, alias detection and verified respelling.

Must pass on case-sensitive Linux and case-insensitive macOS alike, so the
aliasing mount is faked only through the module's two seams (see
``tests.spelling_fakes``). A plain case rename works natively on macOS,
which is why the swap tests ignore it in the fake rather than relying on
the platform.
"""

import os
import shutil
import unicodedata
from pathlib import Path
from typing import Final, override
from unittest.mock import patch

import pytest
from django.test import SimpleTestCase

from codex.librarian.fs import spelling
from codex.librarian.fs.spelling import (
    UNKNOWN,
    Listings,
    SpellingRenameError,
    are_aliases,
    find_aliases,
    fold,
    listed_spelling,
    rename_spelling,
    restore_stranded,
    stranded_name,
)
from tests.spelling_fakes import (
    Breakage,
    FakeAliasingMount,
    fake_stale_stat,
    make_alias,
)
from tests.tmp_dirs import tmp_dir

_ROOT: Final = tmp_dir("codex.tests.fs_spelling")
_LISTED: Final = "The Barbarian.cbz"
_STALE: Final = "the Barbarian.cbz"
_CONTENT: Final = b"comic archive bytes"
_NAME_MAX: Final = 255
#: Rename calls of a swap: the ignored respell, then the three swap steps.
_SWAP_RENAMES: Final = 4


class _SpellingTestBase(SimpleTestCase):
    """A fresh library root per test."""

    @override
    def setUp(self) -> None:
        shutil.rmtree(_ROOT, ignore_errors=True)
        _ROOT.mkdir(parents=True)

    @override
    def tearDown(self) -> None:
        shutil.rmtree(_ROOT, ignore_errors=True)

    @staticmethod
    def _comic(name: str = _LISTED, parent: Path = _ROOT) -> Path:
        parent.mkdir(parents=True, exist_ok=True)
        path = parent / name
        path.write_bytes(_CONTENT)
        return path

    @staticmethod
    def _names(directory: Path = _ROOT) -> set[str]:
        return {path.name for path in directory.iterdir()}


class TestFold(SimpleTestCase):
    """Two spellings share one key; different names do not."""

    def test_case_folds(self) -> None:
        assert fold("The.CBZ") == fold("the.cbz")

    def test_unicode_forms_fold(self) -> None:
        nfc = unicodedata.normalize("NFC", "Café.cbz")
        nfd = unicodedata.normalize("NFD", "Café.cbz")
        assert nfc != nfd
        assert fold(nfc) == fold(nfd)

    def test_aliases_need_one_directory_and_two_strings(self) -> None:
        assert are_aliases(Path("/a/The.cbz"), Path("/a/the.cbz"))
        assert not are_aliases(Path("/a/the.cbz"), Path("/a/the.cbz"))
        assert not are_aliases(Path("/a/The.cbz"), Path("/b/the.cbz"))
        assert not are_aliases(Path("/a/The.cbz"), Path("/a/thee.cbz"))


class TestListedSpelling(_SpellingTestBase):
    """Walk a path's components against what each directory lists."""

    def test_exact_match_returns_the_path(self) -> None:
        path = self._comic()
        with FakeAliasingMount():
            assert listed_spelling(path, _ROOT, Listings()) == path

    def test_one_alias_returns_the_listed_spelling(self) -> None:
        listed = self._comic()
        stale = _ROOT / _STALE
        make_alias(listed, stale)
        with FakeAliasingMount(hidden={stale}):
            assert listed_spelling(stale, _ROOT, Listings()) == listed

    def test_an_aliased_directory_is_walked_through(self) -> None:
        listed = self._comic(parent=_ROOT / "Conan")
        stale = _ROOT / "conan" / listed.name
        with FakeAliasingMount(hidden={_ROOT / "conan"}):
            assert listed_spelling(stale, _ROOT, Listings()) == listed

    def test_absent_is_none(self) -> None:
        with FakeAliasingMount():
            assert listed_spelling(_ROOT / "gone.cbz", _ROOT, Listings()) is None

    def test_two_aliases_are_unknown(self) -> None:
        stale = _ROOT / "tHE.cbz"
        with FakeAliasingMount(extra={_ROOT: ("The.cbz", "THE.cbz")}):
            assert listed_spelling(stale, _ROOT, Listings()) is UNKNOWN

    def test_an_unlistable_directory_is_unknown(self) -> None:
        path = self._comic()

        def refuse(_directory: Path) -> list[str]:
            raise PermissionError(13, "Permission denied")

        with patch.object(spelling, "_listdir", refuse):
            assert listed_spelling(path, _ROOT, Listings()) is UNKNOWN

    def test_a_vanished_directory_is_absent(self) -> None:
        path = _ROOT / "gone" / "x.cbz"
        with FakeAliasingMount():
            assert listed_spelling(path, _ROOT, Listings()) is None

    def test_outside_the_root_is_unknown(self) -> None:
        assert listed_spelling(Path("/elsewhere/x.cbz"), _ROOT, Listings()) is UNKNOWN

    def test_never_lists_above_the_root(self) -> None:
        path = self._comic(parent=_ROOT / "a" / "b")
        with FakeAliasingMount() as mount:
            listed_spelling(path, _ROOT, Listings())
        assert mount.listed
        assert all(d == _ROOT or _ROOT in d.parents for d in mount.listed)

    def test_listings_are_cached_until_forgotten(self) -> None:
        self._comic()
        listings = Listings()
        with FakeAliasingMount() as mount:
            listings.names(_ROOT)
            listings.names(_ROOT)
            assert mount.listed == [_ROOT]
            listings.forget(_ROOT)
            listings.names(_ROOT)
            assert mount.listed == [_ROOT, _ROOT]


class TestFindAliases(_SpellingTestBase):
    """A stale spelling counts only when it really names the listed file."""

    def test_same_file_is_an_alias(self) -> None:
        listed = self._comic()
        stale = _ROOT / _STALE
        make_alias(listed, stale)
        with FakeAliasingMount(hidden={stale}):
            assert find_aliases([str(stale)], _ROOT) == {str(stale): str(listed)}

    def test_unicode_form_is_an_alias(self) -> None:
        name = unicodedata.normalize("NFC", "Café.cbz")
        listed = self._comic(unicodedata.normalize("NFD", name))
        stale = _ROOT / name
        if self._names() == {stale.name}:
            pytest.skip("this filesystem stores names as NFC")
        make_alias(listed, stale)
        with FakeAliasingMount(hidden={stale}):
            assert find_aliases([str(stale)], _ROOT) == {str(stale): str(listed)}

    def test_the_listed_path_itself_is_not_an_alias(self) -> None:
        listed = self._comic()
        with FakeAliasingMount():
            assert find_aliases([str(listed)], _ROOT) == {}

    def test_a_replaced_file_with_no_links_is_an_alias(self) -> None:
        """Bullfrog's state: the old entry stats with the old inode and nlink 0."""
        listed = self._comic()
        stale = _ROOT / _STALE
        with FakeAliasingMount(hidden={stale}), fake_stale_stat(stale, listed):
            assert find_aliases([str(stale)], _ROOT) == {str(stale): str(listed)}

    def test_a_different_file_is_not_an_alias(self) -> None:
        listed = self._comic()
        stale = _ROOT / _STALE
        with (
            FakeAliasingMount(hidden={stale}),
            fake_stale_stat(stale, listed, nlink=1),
        ):
            assert find_aliases([str(stale)], _ROOT) == {}

    def test_a_stale_spelling_that_does_not_answer_is_not_an_alias(self) -> None:
        """Case-sensitive Linux: the other spelling is a real, separate delete."""
        listed = self._comic()
        stale = _ROOT / _STALE
        with (
            FakeAliasingMount(hidden={stale}),
            fake_stale_stat(stale, listed, gone=True),
        ):
            assert find_aliases([str(stale)], _ROOT) == {}

    def test_ambiguous_spellings_are_left_alone(self) -> None:
        listed = self._comic()
        stale = _ROOT / _STALE
        make_alias(listed, stale)
        with FakeAliasingMount(hidden={stale}, extra={_ROOT: ("THE Barbarian.cbz",)}):
            assert find_aliases([str(stale)], _ROOT) == {}


class TestStrandedName(SimpleTestCase):
    """The hidden name is a pure function of the old name."""

    def test_short_name(self) -> None:
        assert stranded_name("The.cbz") == ".The.cbz.codex-rename"

    def test_long_name_is_hashed(self) -> None:
        long_name = "é" * 120 + ".cbz"
        hidden = stranded_name(long_name)
        assert hidden.startswith(".")
        assert hidden.endswith(".codex-rename")
        assert len(os.fsencode(hidden)) <= _NAME_MAX
        assert hidden == stranded_name(long_name)
        assert hidden != stranded_name("ê" * 120 + ".cbz")


class TestRenameSpelling(_SpellingTestBase):
    """A respelling lands, through the swap when the rename is ignored."""

    def _assert_comic_at(self, path: Path, inode: int) -> None:
        assert self._names(path.parent) == {path.name}
        assert path.read_bytes() == _CONTENT
        assert path.stat().st_ino == inode

    def test_a_plain_rename_that_works_is_enough(self) -> None:
        old = self._comic()
        inode = old.stat().st_ino
        target = _ROOT / _STALE
        with FakeAliasingMount(ignore_respell=False) as mount:
            rename_spelling(old, target)
        assert len(mount.renames) == 1
        self._assert_comic_at(target, inode)

    def test_an_ignored_rename_lands_through_the_swap(self) -> None:
        old = self._comic()
        inode = old.stat().st_ino
        target = _ROOT / _STALE
        tmp = _ROOT / stranded_name(old.name)
        with FakeAliasingMount() as mount:
            rename_spelling(old, target)
        self._assert_comic_at(target, inode)
        # The comic leaves before anything takes the new spelling.
        assert mount.renames[0] == (old, target)
        assert mount.renames[1] == (old, tmp)
        assert mount.renames[2][1] == target
        assert mount.renames[2][0].name.startswith(".")
        assert mount.renames[3] == (tmp, target)

    def test_the_cached_listing_is_dropped(self) -> None:
        old = self._comic()
        listings = Listings()
        assert listings.names(_ROOT) == {old.name}
        with FakeAliasingMount():
            rename_spelling(old, _ROOT / _STALE, listings)
        assert listings.names(_ROOT) == {_STALE}

    def test_names_that_are_not_aliases_are_refused(self) -> None:
        old = self._comic()
        with pytest.raises(ValueError, match="not two spellings"):
            rename_spelling(old, _ROOT / "Other.cbz")

    def test_a_listed_target_is_never_replaced(self) -> None:
        old = self._comic()
        inode = old.stat().st_ino
        with (
            FakeAliasingMount(extra={_ROOT: (_STALE,)}) as mount,
            pytest.raises(SpellingRenameError, match="already listed"),
        ):
            rename_spelling(old, _ROOT / _STALE)
        assert not mount.renames
        self._assert_comic_at(old, inode)

    def test_leftovers_from_an_earlier_swap_block_a_new_one(self) -> None:
        old = self._comic()
        inode = old.stat().st_ino
        leftover = _ROOT / stranded_name(old.name)
        leftover.write_bytes(b"earlier")
        with (
            FakeAliasingMount() as mount,
            pytest.raises(SpellingRenameError, match="leftover"),
        ):
            rename_spelling(old, _ROOT / _STALE)
        # Only the ignored first rename ran; the swap never started.
        assert len(mount.renames) == 1
        assert leftover.read_bytes() == b"earlier"
        assert old.read_bytes() == _CONTENT
        assert old.stat().st_ino == inode


class TestRenameSpellingRollback(_SpellingTestBase):
    """Every failing swap step puts the comic back and leaves nothing behind."""

    def _fail_at(self, step: int, how: Breakage) -> None:
        old = self._comic()
        inode = old.stat().st_ino
        with (
            FakeAliasingMount(broken={step: how}),
            pytest.raises(SpellingRenameError, match="it is back at"),
        ):
            rename_spelling(old, _ROOT / _STALE)
        assert self._names() == {old.name}
        assert old.read_bytes() == _CONTENT
        assert old.stat().st_ino == inode

    def test_comic_to_hidden_name_raises(self) -> None:
        self._fail_at(2, "raise")

    def test_comic_to_hidden_name_is_ignored(self) -> None:
        self._fail_at(2, "ignore")

    def test_placeholder_to_new_spelling_raises(self) -> None:
        self._fail_at(3, "raise")

    def test_placeholder_to_new_spelling_is_ignored(self) -> None:
        self._fail_at(3, "ignore")

    def test_comic_over_placeholder_raises(self) -> None:
        self._fail_at(_SWAP_RENAMES, "raise")

    def test_comic_over_placeholder_is_ignored(self) -> None:
        self._fail_at(_SWAP_RENAMES, "ignore")

    def test_a_failed_rollback_names_where_the_comic_is(self) -> None:
        old = self._comic()
        tmp = _ROOT / stranded_name(old.name)
        with (
            FakeAliasingMount(broken={_SWAP_RENAMES: "raise", 5: "raise"}),
            pytest.raises(SpellingRenameError, match="the comic is at") as caught,
        ):
            rename_spelling(old, _ROOT / _STALE)
        assert str(tmp) in str(caught.value)
        # The placeholder is gone; the comic is untouched at its hidden name.
        assert self._names() == {tmp.name}
        assert tmp.read_bytes() == _CONTENT


class TestRestoreStranded(_SpellingTestBase):
    """A comic an interrupted swap parked at its hidden name goes back."""

    def test_nothing_stranded(self) -> None:
        self._comic()
        with FakeAliasingMount():
            assert not restore_stranded(_ROOT / _LISTED, _ROOT, Listings())

    def test_a_stranded_comic_goes_back(self) -> None:
        path = _ROOT / _LISTED
        tmp = self._comic(stranded_name(_LISTED))
        listings = Listings()
        assert listings.names(_ROOT) == {tmp.name}
        with FakeAliasingMount():
            assert restore_stranded(path, _ROOT, listings)
        assert listings.names(_ROOT) == {path.name}
        assert path.read_bytes() == _CONTENT

    def test_a_placeholder_at_the_new_spelling_is_replaced(self) -> None:
        """On an aliasing mount the entry keeps the new spelling."""
        path = _ROOT / _LISTED
        self._comic(stranded_name(_LISTED))
        (_ROOT / _STALE).write_bytes(b"")
        with FakeAliasingMount():
            assert restore_stranded(path, _ROOT, Listings())
        assert self._names() == {_STALE}
        assert (_ROOT / _STALE).read_bytes() == _CONTENT

    def test_a_real_file_at_the_new_spelling_is_never_replaced(self) -> None:
        path = _ROOT / _LISTED
        tmp = self._comic(stranded_name(_LISTED))
        other = _ROOT / _STALE
        other.write_bytes(b"another comic")
        with (
            FakeAliasingMount() as mount,
            pytest.raises(SpellingRenameError, match="interrupted rename"),
        ):
            restore_stranded(path, _ROOT, Listings())
        assert not mount.renames
        assert tmp.read_bytes() == _CONTENT
        assert other.read_bytes() == b"another comic"
