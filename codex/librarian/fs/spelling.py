"""
Tell a path's spelling from the spelling its directory lists, and fix it.

A library bind-mounted from a case-insensitive filesystem into a Linux
container (Docker Desktop on APFS) answers for every spelling of a name:
``stat("the.cbz")`` succeeds while the directory lists ``The.cbz``. Two
consequences drive this module:

* A rename that changes only letter case (or only the Unicode form) can
  return success and do nothing. ``rename_spelling`` checks the listing
  afterwards and, when the rename was ignored, moves the comic through a
  hidden temporary name instead.
* A stale spelling never stops answering, so ``stat`` cannot tell the
  importer it is gone. Only the directory listing knows which spelling is
  real, which is what ``listed_spelling`` and ``find_aliases`` read.

Everything here fails closed. A directory that cannot be listed, a name
with more than one candidate spelling, or a rename that cannot be verified
means "change nothing and say so". No comic file is ever deleted; the only
file this module unlinks is its own empty placeholder, and only after
checking its size and the inode it was created with.

Standard library only, plus ``GONE_ERRORS``. ``_listdir`` and ``_rename``
are the module's only test seams: tests fake an aliasing filesystem through
them on both case-sensitive Linux and case-insensitive macOS.
"""

import hashlib
import os
import stat
import unicodedata
from collections.abc import Iterable
from contextlib import suppress
from enum import Enum
from pathlib import Path
from typing import Final

from codex.librarian.fs.gone import GONE_ERRORS

# Test seams. Nothing else in this module lists or renames.
_listdir = os.listdir
_rename = os.rename

_NAME_MAX: Final = 255
_SHORT_DIGEST: Final = 32
_STRANDED_SUFFIX: Final = ".codex-rename"
_PLACEHOLDER_SUFFIX: Final = ".codex-placeholder"


class Unknown(Enum):
    """A spelling the listings could not settle."""

    UNKNOWN = "unknown"


#: ``listed_spelling`` could not tell: a directory would not list, or a
#: name has more than one candidate spelling. Callers leave it alone.
UNKNOWN: Final = Unknown.UNKNOWN


class SpellingRenameError(OSError):
    """A respelling failed; the message says where the comic is."""


def fold(name: str) -> str:
    """Return the key two spellings of one name share (casefold, then NFC)."""
    return unicodedata.normalize("NFC", name.casefold())


def are_aliases(path: Path, other: Path) -> bool:
    """Whether two paths are different spellings of one name in one directory."""
    return (
        path.parent == other.parent
        and path.name != other.name
        and fold(path.name) == fold(other.name)
    )


def _read_names(directory: Path) -> frozenset[str] | None:
    """List a directory: empty when it is gone, ``None`` when unknown."""
    try:
        return frozenset(_listdir(directory))
    except GONE_ERRORS:
        return frozenset()
    except OSError:
        return None


class Listings:
    """
    Directory listings, read once per directory for one pass.

    A directory the helper renames in is dropped, so the next question
    about it lists it again.
    """

    def __init__(self) -> None:
        """Start with nothing listed."""
        self._names: dict[Path, frozenset[str] | None] = {}
        self._by_key: dict[Path, dict[str, tuple[str, ...]]] = {}

    def names(self, directory: Path) -> frozenset[str] | None:
        """Return the names listed in a directory, or ``None`` when unknown."""
        if directory not in self._names:
            self._names[directory] = _read_names(directory)
        return self._names[directory]

    def spellings(self, directory: Path, name: str) -> tuple[str, ...] | None:
        """Return every listed name that folds like ``name``, or ``None``."""
        names = self.names(directory)
        if names is None:
            return None
        by_key = self._by_key.get(directory)
        if by_key is None:
            grouped: dict[str, list[str]] = {}
            for listed in names:
                grouped.setdefault(fold(listed), []).append(listed)
            by_key = {key: tuple(sorted(group)) for key, group in grouped.items()}
            self._by_key[directory] = by_key
        return by_key.get(fold(name), ())

    def forget(self, directory: Path) -> None:
        """Drop a directory's listing so it is read again."""
        self._names.pop(directory, None)
        self._by_key.pop(directory, None)


def listed_spelling(
    path: Path, root: Path, listings: Listings
) -> Path | Unknown | None:
    """
    Return ``path`` as its directories list it, below the library root.

    Each component is matched exactly first. A component listed only under
    one other spelling takes that spelling; two or more candidates are
    ``UNKNOWN``, as is a directory that cannot be listed or a path outside
    ``root``. A component not listed at all means the path is absent:
    ``None``. Never lists anything above ``root``.
    """
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return UNKNOWN
    current = root
    for part in parts:
        spellings = listings.spellings(current, part)
        if spellings is None:
            return UNKNOWN
        if part in spellings:
            listed = part
        elif len(spellings) == 1:
            listed = spellings[0]
        elif spellings:
            return UNKNOWN
        else:
            return None
        current = current / listed
    return current


def _is_alias(stale: Path, listed: Path) -> bool:
    """
    Whether a stale spelling still names the file listed under another.

    Either both spellings are the same file, or the stale one is a cached
    entry for a file that was since replaced, which reports no links. An
    inode of zero proves nothing: some network and FUSE filesystems give
    every file the same one.
    """
    try:
        stale_stat = stale.stat()
    except OSError:
        return False
    if not stale_stat.st_ino:
        return False
    if stale_stat.st_nlink == 0:
        return True
    try:
        listed_stat = listed.stat()
    except OSError:
        return False
    return os.path.samestat(stale_stat, listed_stat)


def find_aliases(
    paths: Iterable[str], root: Path, listings: Listings | None = None
) -> dict[str, str]:
    """
    Map each stale spelling among ``paths`` to the spelling listed on disk.

    A path qualifies when it still answers ``stat``, its directories list
    it under exactly one other spelling, and that spelling is the same
    file, or the stale one reports no links at all.
    """
    listings = listings if listings is not None else Listings()
    aliases: dict[str, str] = {}
    for path_str in paths:
        path = Path(path_str)
        listed = listed_spelling(path, root, listings)
        if isinstance(listed, Path) and listed != path and _is_alias(path, listed):
            aliases[path_str] = str(listed)
    return aliases


def _hidden_name(name: str, suffix: str) -> str:
    """Return ``.<name><suffix>``, or a hash of the name when that is too long."""
    full = f".{name}{suffix}"
    if len(os.fsencode(full)) <= _NAME_MAX:
        return full
    digest = hashlib.sha256(os.fsencode(name)).hexdigest()[:_SHORT_DIGEST]
    return f".{digest}{suffix}"


def stranded_name(name: str) -> str:
    """
    Name the hidden file a respelling parks the comic at.

    A pure function of the comic's old name, so the importer can find a
    comic a crash left there and put it back.
    """
    return _hidden_name(name, _STRANDED_SUFFIX)


def _placeholder_name(name: str) -> str:
    """Name the empty file a respelling creates under the new spelling."""
    return _hidden_name(name, _PLACEHOLDER_SUFFIX)


def _fresh_names(directory: Path) -> frozenset[str]:
    """List a directory now, uncached; any error propagates."""
    return frozenset(_listdir(directory))


def _holds(path: Path, comic: os.stat_result) -> bool:
    """Whether ``path`` is the comic: same file, same size."""
    try:
        now = path.stat()
    except OSError:
        return False
    return os.path.samestat(now, comic) and now.st_size == comic.st_size


def _is_empty_file(path: Path) -> bool:
    """Whether ``path`` is a zero-byte regular file."""
    try:
        now = path.lstat()
    except OSError:
        return False
    return stat.S_ISREG(now.st_mode) and now.st_size == 0


def _remove_placeholder(path: Path, inode: int) -> None:
    """Unlink our own placeholder, and nothing else, if it is at ``path``."""
    try:
        now = path.lstat()
    except OSError:
        return
    if stat.S_ISREG(now.st_mode) and now.st_size == 0 and now.st_ino == inode:
        path.unlink()


def _expect(
    directory: Path, listed: tuple[str, ...], unlisted: tuple[str, ...]
) -> None:
    """Raise unless the directory lists every ``listed`` name and no ``unlisted``."""
    names = _fresh_names(directory)
    missing = [name for name in listed if name not in names]
    present = [name for name in unlisted if name in names]
    if missing or present:
        msg = f"{directory} does not list {missing} or still lists {present}"
        raise SpellingRenameError(msg)


def _check_swap_room(names: frozenset[str], old: Path, *hidden: Path) -> None:
    """Refuse a swap unless only the comic holds its name and no hidden name is taken."""
    key = fold(old.name)
    rivals = sorted(name for name in names if fold(name) == key and name != old.name)
    if rivals:
        msg = f"cannot respell {old}: {rivals} also listed"
        raise SpellingRenameError(msg)
    hidden_keys = {fold(path.name) for path in hidden}
    leftovers = sorted(name for name in names if fold(name) in hidden_keys)
    if leftovers:
        msg = f"cannot respell {old}: leftover {leftovers} from an earlier rename"
        raise SpellingRenameError(msg)


def _create_placeholder(path: Path) -> int:
    """Create an empty file exclusively and return its inode."""
    with path.open("xb") as handle:
        return os.fstat(handle.fileno()).st_ino


def _locate(comic: os.stat_result, *candidates: Path) -> Path:
    """
    Return the first candidate that is listed and is the comic.

    Listed, not merely answering ``stat``: an aliasing mount can keep
    answering for a name the comic has already left. Falls back to the
    directory when none qualifies.
    """
    directory = candidates[0].parent
    try:
        names = _fresh_names(directory)
    except OSError:
        names = None
    for where in candidates:
        if (names is None or where.name in names) and _holds(where, comic):
            return where
    return directory


def _move_back(old: Path, tmp: Path, comic: os.stat_result) -> Path:
    """Rename the comic from its hidden name back to ``old``; return where it is."""
    names = _fresh_names(old.parent)
    if any(fold(name) == fold(old.name) for name in names):
        # Something still holds the old name's spelling. Renaming onto it
        # on an aliasing mount would replace it.
        return tmp
    _rename(tmp, old)
    return _locate(comic, old, tmp)


def _roll_back(
    old: Path,
    target: Path,
    tmp: Path,
    placeholder: Path,
    placeholder_inode: int | None,
    comic: os.stat_result,
) -> Path:
    """
    Undo a failed swap as far as it is safe to; return where the comic is.

    The placeholder goes first: on an aliasing mount, renaming the comic
    back while the placeholder holds the new spelling would land it there.
    """
    with suppress(OSError):
        if placeholder_inode is not None:
            _remove_placeholder(placeholder, placeholder_inode)
            _remove_placeholder(target, placeholder_inode)
        names = _fresh_names(old.parent)
        if old.name not in names and tmp.name in names and _holds(tmp, comic):
            return _move_back(old, tmp, comic)
    return _locate(comic, old, tmp, target)


def _swap(old: Path, target: Path, comic: os.stat_result) -> None:
    """
    Respell through a hidden name when a plain rename was ignored.

    Never rename onto the new spelling while the comic is still at the old
    one: on an aliasing mount that replaces the comic. So the comic moves
    away first, an empty placeholder takes the new spelling (which makes
    the directory entry carry it), and the comic replaces the placeholder.
    """
    directory = old.parent
    tmp = directory / stranded_name(old.name)
    placeholder = directory / _placeholder_name(old.name)
    _check_swap_room(_fresh_names(directory), old, tmp, placeholder)
    placeholder_inode: int | None = None
    try:
        _rename(old, tmp)
        _expect(directory, (tmp.name,), (old.name,))
        placeholder_inode = _create_placeholder(placeholder)
        _rename(placeholder, target)
        _expect(directory, (target.name,), (placeholder.name,))
        _rename(tmp, target)
        _expect(directory, (target.name,), (old.name, tmp.name, placeholder.name))
        if not _holds(target, comic):
            msg = f"{target} is not the comic after the rename"
            raise SpellingRenameError(msg)
    except OSError as exc:
        where = _roll_back(old, target, tmp, placeholder, placeholder_inode, comic)
        state = "it is back at" if where == old else "the comic is at"
        msg = f"could not respell {old.name} as {target.name} ({exc}); {state} {where}"
        raise SpellingRenameError(msg) from exc


def _respell(old: Path, target: Path) -> None:
    """Rename, and swap through a hidden name when the rename was ignored."""
    directory = old.parent
    names = _fresh_names(directory)
    if old.name not in names:
        msg = f"cannot respell {old}: {old.name} is not listed"
        raise SpellingRenameError(msg)
    if target.name in names:
        msg = f"cannot respell {old}: {target.name} is already listed"
        raise SpellingRenameError(msg)
    comic = old.stat()
    _rename(old, target)
    names = _fresh_names(directory)
    if target.name in names and old.name not in names:
        if not _holds(target, comic):
            msg = f"{target} is listed after the rename but is not the comic"
            raise SpellingRenameError(msg)
        return
    if old.name not in names or target.name in names:
        msg = f"rename of {old} left an unexpected listing; check {directory}"
        raise SpellingRenameError(msg)
    _swap(old, target, comic)


def rename_spelling(old: Path, target: Path, listings: Listings | None = None) -> None:
    """
    Respell a file in place and verify the directory lists the new spelling.

    ``old`` and ``target`` must be two spellings of one name in one
    directory. A plain rename is tried first; when the listing still shows
    the old spelling, the comic moves to a hidden name, an empty
    placeholder takes the new spelling, and the comic replaces it. Each
    step is checked by listing, and the result by inode and size. On
    failure the comic is renamed back to ``old`` and
    ``SpellingRenameError`` is raised; if that is not possible either, the
    error names where the comic is.
    """
    if not are_aliases(old, target):
        msg = f"{old} and {target} are not two spellings of one name"
        raise ValueError(msg)
    try:
        _respell(old, target)
    finally:
        if listings is not None:
            listings.forget(old.parent)


def restore_stranded(path: Path, root: Path, listings: Listings) -> bool:
    """
    Put back a comic an interrupted respelling left at its hidden name.

    Returns whether it moved one. The comic goes back to ``path``; if the
    swap had already given the new spelling to its placeholder, that
    spelling survives the restore and ``path`` then reads as an alias.
    Refuses, raising ``SpellingRenameError``, when anything but an empty
    file holds the name, because the rename would replace it.
    """
    parent = listed_spelling(path.parent, root, listings)
    if not isinstance(parent, Path):
        return False
    names = listings.names(parent)
    tmp_name = stranded_name(path.name)
    if names is None or tmp_name not in names:
        return False
    holders = listings.spellings(parent, path.name) or ()
    if path.name in holders or not all(
        _is_empty_file(parent / name) for name in holders
    ):
        msg = f"{parent / tmp_name} was left by an interrupted rename, but {holders} hold {path.name}"
        raise SpellingRenameError(msg)
    try:
        _rename(parent / tmp_name, parent / path.name)
    finally:
        listings.forget(parent)
    return True
