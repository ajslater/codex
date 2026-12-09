"""
Fake a case-insensitive bind mount through ``codex.librarian.fs.spelling``.

The suite runs on case-sensitive Linux and on case-insensitive macOS, and
neither is the mount that matters: Docker Desktop over APFS, which answers
``stat`` for every spelling of a name but lists only one, and ignores a
rename between two spellings. Only the module's two seams are faked;
``os.*`` stays real, because ``presave``, ``confirm_deleted`` and the read
phase need real calls.

* ``make_alias`` makes a stale spelling answer ``stat`` for a listed file
  or directory on either platform: macOS already does, Linux gets a hard
  link (a symlink for a directory), and the fake listing hides it.
* ``FakeAliasingMount`` patches ``_listdir`` to hide those spellings and
  ``_rename`` to act like the mount: a rename between two spellings of one
  name is ignored, and a rename onto a name listed under another spelling
  replaces that entry and keeps its spelling. It can also break a chosen
  rename call, by its 1-based position, to exercise each rollback.
"""

import os
from collections.abc import Generator, Iterable, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final, Literal, Self
from unittest.mock import patch

from codex.librarian.fs import spelling
from codex.librarian.fs.spelling import are_aliases, fold

_REAL_RENAME = os.rename
_REAL_LISTDIR = os.listdir
# Positions in ``os.stat_result``'s tuple form.
_ST_INO: Final = 1
_ST_NLINK: Final = 3

type Breakage = Literal["raise", "ignore"]


def make_alias(listed: Path, stale: Path) -> None:
    """Make ``stale`` answer ``stat`` for the file or directory at ``listed``."""
    if stale.exists():
        return
    if listed.is_dir():
        stale.symlink_to(listed, target_is_directory=True)
    else:
        os.link(listed, stale)


@contextmanager
def fake_stale_stat(
    stale: Path,
    listed: Path,
    *,
    nlink: int = 0,
    gone: bool = False,
    same_file: bool = False,
) -> Generator[None]:
    """
    Make ``stale`` stat as a different inode with ``nlink`` links, or not at all.

    The default is bullfrog's state: a cached entry for a file that was
    since replaced, still answering with the old inode and no links.
    ``same_file`` answers with ``listed``'s own stat instead, for a stale
    spelling that only comes to exist partway through a test. Patches
    ``Path.stat`` for that one path only; every other path, and
    ``os.stat``, stays real.
    """
    real_stat = Path.stat

    def stat(self: Path, *args: Any, **kwargs: Any) -> os.stat_result:
        if self != stale:
            return real_stat(self, *args, **kwargs)
        if gone:
            raise FileNotFoundError(2, "No such file or directory", str(self))
        if same_file:
            return real_stat(listed)
        fields = list(real_stat(listed))
        fields[_ST_INO] += 1
        fields[_ST_NLINK] = nlink
        return os.stat_result(fields)

    with patch.object(Path, "stat", stat):
        yield


class FakeAliasingMount:
    """Patch spelling's seams to behave like Docker Desktop over APFS."""

    def __init__(
        self,
        hidden: Iterable[Path] = (),
        *,
        extra: Mapping[Path, Iterable[str]] | None = None,
        broken: Mapping[int, Breakage] | None = None,
        ignore_respell: bool = True,
    ) -> None:
        """Hide ``hidden``, add ``extra`` names, break ``broken`` rename calls."""
        self.hidden = frozenset(hidden)
        self.extra = {Path(d): tuple(names) for d, names in (extra or {}).items()}
        self.broken = dict(broken or {})
        self.ignore_respell = ignore_respell
        self.renames: list[tuple[Path, Path]] = []
        self.listed: list[Path] = []
        self._patches = (
            patch.object(spelling, "_listdir", self.listdir),
            patch.object(spelling, "_rename", self.rename),
        )

    def listdir(self, directory: str | Path) -> list[str]:
        """List for real, minus hidden spellings, plus any extra names."""
        path = Path(directory)
        self.listed.append(path)
        names = [n for n in _REAL_LISTDIR(path) if path / n not in self.hidden]
        return names + [n for n in self.extra.get(path, ()) if n not in names]

    def rename(self, src: str | Path, dst: str | Path) -> None:
        """Rename for real unless this call is broken or a respelling."""
        source, dest = Path(src), Path(dst)
        self.renames.append((source, dest))
        match self.broken.get(len(self.renames)):
            case "raise":
                raise OSError(5, "Input/output error", str(source))
            case "ignore":
                return
            case _:
                pass
        if self.ignore_respell and are_aliases(source, dest):
            return
        _REAL_RENAME(source, self._replaced_entry(source, dest))

    def _replaced_entry(self, source: Path, dest: Path) -> Path:
        """Return the entry a rename onto ``dest`` replaces, keeping its spelling."""
        names = self.listdir(dest.parent)
        if dest.name in names:
            return dest
        key = fold(dest.name)
        others = [
            name for name in names if fold(name) == key and dest.parent / name != source
        ]
        return dest.parent / others[0] if len(others) == 1 else dest

    def __enter__(self) -> Self:
        """Start both patches."""
        for patcher in self._patches:
            patcher.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        """Stop both patches."""
        for patcher in self._patches:
            patcher.stop()
